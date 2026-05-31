import socket
import threading
import time
import base64
from cryptography.fernet import Fernet
from protocol import Protocol


class Client:
    def __init__(self, root, server_ip, server_tcp_port=9999, server_udp_port=9999):
        self.root = root
        self.server_ip = server_ip
        self.server_tcp_port = server_tcp_port
        self.server_udp_port = server_udp_port

        self.client_id = None
        self.cipher = None  # Will hold the shared room key

        self.mode = None
        self.room_users = {}
        self.app_launched = False
        self.current_ui = None
        self.is_ready = False
        self.video_buffer = {}
        self.lock = threading.Lock()

        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)

        from mainMenu_UI import MainMenuUI
        self._init_ui(MainMenuUI)

    def _init_ui(self, UIClass):
        if self.current_ui: self.current_ui.destroy()
        self.current_ui = UIClass(self.root, self)

    def start_connection(self, username):
        self.client_id = username
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.udp_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        threading.Thread(target=self._connect_to_server, daemon=True).start()

    def _connect_to_server(self):
        while not self.is_ready:
            try:
                self.sock.connect((self.server_ip, self.server_tcp_port))

                # 1. Generate RSA Keys
                private_key, public_bytes = Protocol.generate_rsa_keypair()

                # 2. Send Public Key to Server
                pub_b64 = base64.b64encode(public_bytes).decode('utf-8')
                self.sock.sendall(f"PUBKEY:{pub_b64}\n".encode('utf-8'))

                # 3. Wait for Server to send back the encrypted Room Key
                buffer = b""
                room_key_received = False
                while not room_key_received:
                    data = self.sock.recv(10240)
                    buffer += data
                    while b"\n" in buffer:
                        line, buffer = buffer.split(b"\n", 1)
                        plain_line = line.decode('utf-8', errors='ignore')

                        if plain_line.startswith("ROOMKEY:"):
                            enc_room_key_b64 = plain_line.split(":", 1)[1]
                            enc_room_key = base64.b64decode(enc_room_key_b64)

                            # Decrypt it with our Private Key!
                            room_key = Protocol.decrypt_rsa(private_key, enc_room_key)
                            self.cipher = Fernet(room_key)
                            room_key_received = True

                # 4. Handshake complete! Start standard secure loop
                threading.Thread(target=self._receive_task, daemon=True).start()
                self.send_packet(f"AUTH:{self.client_id}")
                break

            except Exception as e:
                time.sleep(2)

    def _on_ready(self):
        self.is_ready = True
        threading.Thread(target=self._udp_receive_task, daemon=True).start()

        # --- NEW CHAT INITIALIZATION ---
        if not hasattr(self, 'chat_ui'):
            from chat_UI import ChatUI
            self.chat_ui = ChatUI(self.root, self)
        # -------------------------------

        if hasattr(self.current_ui, 'show_room_view'):
            self.current_ui.show_room_view()

    def send_packet(self, text):
        packet = Protocol.encrypt_symmetric(text, self.cipher)
        try:
            self.sock.sendall(packet)
        except:
            pass


    def set_mode(self, new_mode):
        self.mode = new_mode
        self.send_packet(f"MODE:{self.client_id}:{new_mode}")
        if self.current_ui and hasattr(self.current_ui, 'update_roster'):
            self.current_ui.update_roster()
        self._check_consensus()

    def _check_consensus(self):
        if not self.room_users: return
        all_modes = list(self.room_users.values()) + [self.mode]
        if None not in all_modes and len(set(all_modes)) == 1:
            self.root.after(10, self.launch_tool)

    def launch_tool(self):
        if self.app_launched: return
        self.app_launched = True
        self.current_ui.destroy()

        if self.mode == "canvas":
            from canvas_UI import CanvasUI
            self.current_ui = CanvasUI(self.root, self)
        elif self.mode == "text":
            from textEditor_UI import TextEditorUI
            self.current_ui = TextEditorUI(self.root, self)
        elif self.mode == "screen":  # <--- UPDATED FROM "video"
            from screenShare_UI import ScreenShareUI  # <--- UPDATED IMPORT
            self.current_ui = ScreenShareUI(self.root, self)

    def _receive_task(self):
        buffer = b""
        while True:
            try:
                data = self.sock.recv(1048576)
                if not data: break
                buffer += data
                while b"\n" in buffer:
                    line, buffer = buffer.split(b"\n", 1)
                    # Decrypt the incoming symmetric packet
                    plain = Protocol.decrypt_symmetric(line, self.cipher)
                    if plain: self.root.after(0, self._handle_incoming, plain)
            except:
                break

    def send_video_udp(self, base64_str):
        if not self.cipher: return
        try:
            frame_id = str(int(time.time() * 1000))[-6:]
            chunk_size = 3000
            total_chunks = (len(base64_str) // chunk_size) + 1

            for i in range(total_chunks):
                # Slice the string into a smaller chunk
                chunk_data = base64_str[i * chunk_size: (i + 1) * chunk_size]

                # Format: chunk_index | total_chunks | frame_id | chunk_data
                payload = f"{i}|{total_chunks}|{frame_id}|{chunk_data}"

                encrypted_payload = Protocol.encrypt_symmetric(payload, self.cipher)
                data = f"{self.client_id}:".encode('utf-8') + encrypted_payload
                self.udp_sock.sendto(data, (self.server_ip, self.server_udp_port))
        except Exception as e:
            print(f"[UDP Send Error]: {e}")

    def _udp_receive_task(self):
        while True:
            try:
                data, addr = self.udp_sock.recvfrom(65507)
                if not data: continue
                parts = data.split(b":", 1)
                if len(parts) == 2:
                    sender_id = parts[0].decode('utf-8', errors='ignore')
                    encrypted_video = parts[1]
                    plain_b64 = Protocol.decrypt_symmetric(encrypted_video, self.cipher)

                    if plain_b64:
                        clean_payload = plain_b64.strip()
                        payload_parts = clean_payload.split("|", 3)

                        # Reassemble the chunks!
                        if len(payload_parts) == 4:
                            c_idx, c_total, f_id, c_data = payload_parts
                            c_idx, c_total = int(c_idx), int(c_total)

                            # Setup the buffer for this user and frame
                            if sender_id not in self.video_buffer:
                                self.video_buffer[sender_id] = {}
                            if f_id not in self.video_buffer[sender_id]:
                                self.video_buffer[sender_id][f_id] = {"chunks": [""] * c_total, "count": 0,
                                                                      "time": time.time()}

                            # Slot the chunk into the correct order
                            if not self.video_buffer[sender_id][f_id]["chunks"][c_idx]:
                                self.video_buffer[sender_id][f_id]["chunks"][c_idx] = c_data
                                self.video_buffer[sender_id][f_id]["count"] += 1

                            # If we have all pieces, glue it together and render!
                            if self.video_buffer[sender_id][f_id]["count"] == c_total:
                                full_frame = "".join(self.video_buffer[sender_id][f_id]["chunks"])
                                self.root.after_idle(lambda s=sender_id, d=full_frame: self._handle_video(s, d))
                                del self.video_buffer[sender_id][f_id]  # Free memory

                            # Cleanup stale frames (dropped packets) so memory doesn't leak
                            now = time.time()
                            stale = [fid for fid, dat in self.video_buffer[sender_id].items() if
                                     now - dat["time"] > 1.0]
                            for fid in stale:
                                del self.video_buffer[sender_id][fid]
            except Exception as e:
                # Uncomment to debug dropped packets
                # print(f"[UDP Receive Error]: {e}")
                continue

    def _handle_video(self, sender_id, base64_data):
        if not self.app_launched: return
        if self.current_ui and hasattr(self.current_ui, 'update_remote_video'):
            self.current_ui.update_remote_video(sender_id, base64_data)

    def _handle_incoming(self, plain):
        if plain.startswith("ACCEPT:"):
            self.client_id = plain.split(":")[1]
            self.udp_sock.sendto(f"LINK:{self.client_id}".encode(), (self.server_ip, self.server_udp_port))
            with self.lock:
                self.root.after(0, self._on_ready)

        elif plain.startswith("ROSTER:"):
            ids = plain.split(":")[1].split(",")
            for i in ids: self.room_users[i] = None
            if hasattr(self.current_ui, 'update_roster'): self.current_ui.update_roster()

        elif plain.startswith("JOIN:"):
            new_id = plain.split(":")[1]
            self.room_users[new_id] = None
            if self.mode: self.send_packet(f"MODE:{self.client_id}:{self.mode}")
            if hasattr(self.current_ui, 'update_roster'): self.current_ui.update_roster()

        elif plain.startswith("LEAVE:"):
            old_id = plain.split(":")[1]
            if old_id in self.room_users: del self.room_users[old_id]
            if hasattr(self.current_ui, 'update_roster'): self.current_ui.update_roster()

        elif plain.startswith("MODE:"):
            parts = plain.split(":")
            if len(parts) == 3:
                sender, m = parts[1], parts[2]
                if m == "menu":
                    if sender in self.room_users: self.room_users[sender] = None
                    self.root.after(0, self.reset_to_menu)
                else:
                    if sender in self.room_users: self.room_users[sender] = m
                if hasattr(self.current_ui, 'update_roster'): self.current_ui.update_roster()
                self._check_consensus()

        # --- THE FIX: We moved the MSG router out here so it works ANYWHERE! ---
        elif plain.startswith("MSG:"):
            parts = plain.split(":", 2)
            if len(parts) == 3:
                sender, msg = parts[1], parts[2]
                if hasattr(self, 'chat_ui'):
                    self.chat_ui.display_message(sender, msg)
        # ------------------------------------------------------------------------

        elif self.app_launched and self.current_ui:
            if plain.startswith("DRW:"):
                coords = list(map(int, plain.split(":")[1].split(",")))
                self.current_ui.remote_draw(*coords)
            elif plain.startswith("TXT:"):
                if hasattr(self.current_ui, 'sync_text'):
                    self.current_ui.sync_text(plain[4:])
            elif plain.startswith("VDO_CLAIM:"):
                presenter_id = plain.split(":")[1]
                if hasattr(self.current_ui, 'set_presenter'):
                    self.current_ui.set_presenter(presenter_id)
            elif plain.startswith("VDO_RELEASE:"):
                if hasattr(self.current_ui, 'set_presenter'):
                    self.current_ui.set_presenter(None)
            elif plain.startswith("CLR:"):
                if hasattr(self.current_ui, 'clear_canvas_remote'):
                    self.current_ui.clear_canvas_remote()

    def request_menu_return(self):
        self.send_packet("CLR:")
        self.send_packet(f"MODE:{self.client_id}:menu")
        self.root.after(0, self.reset_to_menu)

    def reset_to_menu(self):
        if self.current_ui: self.current_ui.destroy()
        self.mode = None
        for u in self.room_users: self.room_users[u] = None
        self.app_launched = False
        from mainMenu_UI import MainMenuUI
        self.current_ui = MainMenuUI(self.root, self)

    def on_closing(self):
        self.root.destroy()