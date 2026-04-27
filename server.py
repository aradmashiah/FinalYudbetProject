import socket
import threading
import base64
from cryptography.fernet import Fernet
from protocol import Protocol


class RelayServer:
    def __init__(self, host='0.0.0.0', tcp_port=9999, udp_port=9999):
        self.host = host
        self.tcp_port = tcp_port
        self.udp_port = udp_port
        self.clients = {}
        self.lock = threading.Lock()

        # Generate the master symmetric key for the room
        self.room_key = Fernet.generate_key()
        self.cipher = Fernet(self.room_key)
        print(f"[*] Generated Secure Master Room Key.")

        self.tcp_server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.tcp_server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.tcp_server.bind((self.host, self.tcp_port))
        self.tcp_server.listen(20)

        self.udp_server = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.udp_server.bind((self.host, self.udp_port))

    def start(self):
        print(f"[*] Hybrid Secure Room Active. TCP: {self.tcp_port} | UDP: {self.udp_port}")
        threading.Thread(target=self._udp_listener, daemon=True).start()
        while True:
            conn, addr = self.tcp_server.accept()
            threading.Thread(target=self._handle_tcp_client, args=(conn, addr), daemon=True).start()

    def _broadcast_tcp(self, sender_id, data):
        with self.lock:
            for cid, cinfo in self.clients.items():
                if cid != sender_id:
                    try:
                        cinfo['tcp'].sendall(data)
                    except:
                        pass

    def _handle_tcp_client(self, conn, addr):
        client_id = None
        buffer = b""
        handshake_complete = False

        try:
            while True:
                data = conn.recv(1048576)
                if not data: break
                buffer += data

                while b"\n" in buffer:
                    line, buffer = buffer.split(b"\n", 1)

                    # STEP 1: THE RSA HANDSHAKE
                    if not handshake_complete:
                        plain_line = line.decode('utf-8', errors='ignore')
                        if plain_line.startswith("PUBKEY:"):
                            # Read the client's public key
                            pub_b64 = plain_line.split(":", 1)[1]
                            pub_bytes = base64.b64decode(pub_b64)
                            client_pub_key = Protocol.load_public_key(pub_bytes)

                            # Encrypt our Room Key using their Public Key
                            enc_room_key = Protocol.encrypt_rsa(client_pub_key, self.room_key)
                            enc_room_key_b64 = base64.b64encode(enc_room_key).decode('utf-8')

                            # Send it back
                            conn.sendall(f"ROOMKEY:{enc_room_key_b64}\n".encode('utf-8'))
                            handshake_complete = True
                        continue

                    # STEP 2: NORMAL COMMUNICATION
                    plain = Protocol.decrypt_symmetric(line, self.cipher)

                    if plain and plain.startswith("AUTH:"):
                        requested_id = plain.split(":")[1]
                        with self.lock:
                            client_id = requested_id
                            counter = 2
                            while client_id in self.clients:
                                client_id = f"{requested_id}_{counter}"
                                counter += 1

                            self.clients[client_id] = {'tcp': conn, 'udp_addr': None}
                            print(f"[+] Client {client_id} securely authenticated.")

                            # Give the client their official name via symmetric encryption
                            conn.sendall(Protocol.encrypt_symmetric(f"ACCEPT:{client_id}", self.cipher))

                            existing = [c for c in self.clients if c != client_id]
                            if existing:
                                conn.sendall(Protocol.encrypt_symmetric(f"ROSTER:{','.join(existing)}", self.cipher))

                        self._broadcast_tcp(client_id, Protocol.encrypt_symmetric(f"JOIN:{client_id}", self.cipher))

                    else:
                        if client_id:
                            # Forward the raw encrypted bytes to everyone else
                            self._broadcast_tcp(client_id, line + b"\n")

        except Exception as e:
            pass
        finally:
            if client_id: self._cleanup_client(client_id)
            conn.close()

    def _udp_listener(self):
        while True:
            try:
                data, addr = self.udp_server.recvfrom(65507)

                # 1. Catch the Viewer's LINK packet so they can receive video!
                try:
                    plain = data.decode('utf-8')
                    if plain.startswith("LINK:"):
                        client_id = plain.split(":")[1]
                        with self.lock:
                            if client_id in self.clients:
                                self.clients[client_id]['udp_addr'] = addr
                        continue # Done processing this packet
                except:
                    pass

                # 2. Route the fully encrypted UDP Video packets
                parts = data.split(b":", 1)
                if len(parts) == 2:
                    sender_id = parts[0].decode('utf-8', errors='ignore')

                    with self.lock:
                        # Automatically link the Presenter
                        if sender_id in self.clients:
                            self.clients[sender_id]['udp_addr'] = addr

                        # Forward the frame to all registered Viewers
                        for cid, cinfo in self.clients.items():
                            if cid != sender_id and cinfo['udp_addr']:
                                try:
                                    self.udp_server.sendto(data, cinfo['udp_addr'])
                                except:
                                    pass
            except:
                pass


    def _cleanup_client(self, client_id):
        with self.lock:
            if client_id in self.clients:
                del self.clients[client_id]
        if client_id:
            self._broadcast_tcp(client_id, Protocol.encrypt_symmetric(f"LEAVE:{client_id}", self.cipher))


if __name__ == "__main__":
    RelayServer().start()