import tkinter as tk
import cv2
import threading
import base64
import io
import time
import numpy as np
import mss
from PIL import Image, ImageTk


class ScreenShareUI:
    def __init__(self, root, client):
        self.root = root
        self.client = client
        self.is_running = True

        # Track who is currently sharing
        self.presenter = None
        self.is_capturing = False

        self.frame = tk.Frame(root, bg="black")
        self.frame.pack(expand=True, fill="both")

        # --- TOOLBAR ---
        self.toolbar = tk.Frame(self.frame, bg="#333333")
        self.toolbar.pack(side=tk.TOP, fill=tk.X)

        tk.Button(self.toolbar, text="⬅ Leave Room", bg="red", fg="white", command=self.close).pack(side=tk.LEFT,
                                                                                                    pady=5, padx=5)

        self.share_btn = tk.Button(self.toolbar, text="▶ Start Sharing Screen", bg="lightblue",
                                   font=("Arial", 10, "bold"), command=self.toggle_share)
        self.share_btn.pack(side=tk.LEFT, pady=5, padx=10)

        self.status_lbl = tk.Label(self.toolbar, text="Waiting for a presenter...", bg="#333333", fg="white",
                                   font=("Arial", 10))
        self.status_lbl.pack(side=tk.RIGHT, padx=10)

        # --- VIEWING AREA ---
        self.video_container = tk.Frame(self.frame, bg="gray10")
        self.video_container.pack(expand=True, fill="both", padx=10, pady=10)

        self.screen_lbl = tk.Label(self.video_container, bg="black")
        self.screen_lbl.pack(expand=True, fill="both")

        # THE FIX: Tell the server exactly where we are so we can receive video!
        self.ping_server()

    def ping_server(self):
        """Sends a UDP packet to pierce the firewall and register as a Viewer."""
        try:
            packet = f"LINK:{self.client.client_id}".encode()
            self.client.udp_sock.sendto(packet, (self.client.server_ip, self.client.server_udp_port))
        except:
            pass

    def toggle_share(self):
        if self.presenter is None:
            self.client.send_packet(f"VDO_CLAIM:{self.client.client_id}")
            self.set_presenter(self.client.client_id)

        elif self.presenter == self.client.client_id:
            self.client.send_packet("VDO_RELEASE:")
            self.set_presenter(None)

    def set_presenter(self, presenter_id):
        self.presenter = presenter_id

        # THE FIX: Ping the server again on state change just to be safe
        self.ping_server()

        if presenter_id is None:
            self.status_lbl.config(text="Waiting for a presenter...", fg="white")
            self.share_btn.config(text="▶ Start Sharing Screen", bg="lightblue", state="normal")
            self.screen_lbl.config(image="")
            self.is_capturing = False

        elif presenter_id == self.client.client_id:
            self.status_lbl.config(text="🟢 You are presenting", fg="lightgreen")
            self.share_btn.config(text="⏹ Stop Sharing", bg="orange", state="normal")

            self.is_capturing = True
            threading.Thread(target=self.capture_local_screen, daemon=True).start()

        else:
            self.status_lbl.config(text=f"👀 Viewing {presenter_id}'s Screen", fg="yellow")
            self.share_btn.config(text="Someone is presenting", bg="gray", state="disabled")
            self.is_capturing = False

    def update_remote_video(self, sender_id, base64_str):
        if not self.is_running or sender_id != self.presenter:
            return

        # THE FIX: If Tkinter is still busy drawing the last frame, drop this new one!
        # This prevents the UI from freezing due to a flooded event queue.
        if getattr(self, 'is_drawing', False):
            return

        try:
            img_data = base64.b64decode(base64_str)
            image = Image.open(io.BytesIO(img_data))

            window_width = self.video_container.winfo_width()
            window_height = self.video_container.winfo_height()

            if window_width > 10 and window_height > 10:
                # THE FIX: Swap LANCZOS for BILINEAR.
                # It is exponentially faster and required for real-time video.
                image = image.resize((window_width, window_height), Image.Resampling.BILINEAR)

            photo = ImageTk.PhotoImage(image)

            # Lock the drawing state and schedule the UI update
            self.is_drawing = True
            self.root.after(0, self._apply_image, photo)

        except Exception as e:
            print(f"Receive Error: {e}")

    def _apply_image(self, photo):
        """Helper method that only runs on the Tkinter main thread"""
        self.screen_lbl.config(image=photo)
        self.screen_lbl.image = photo

        # Unlock the drawing state so the next frame can be processed
        self.is_drawing = False

    def capture_local_screen(self):
        """Runs in the background ONLY when you are the presenter."""
        with mss.mss() as sct:
            monitor = sct.monitors[0]

            while self.is_running and self.is_capturing:
                try:
                    sct_img = sct.grab(monitor)
                    frame = np.array(sct_img)

                    # 1. DOWNSCALE RESOLUTION: 1080p is too big for raw UDP.
                    # 640x360 or 854x480 is the sweet spot for P2P performance.
                    # INTER_AREA is the most efficient algorithm for shrinking images.
                    frame = cv2.resize(frame, (640, 360), interpolation=cv2.INTER_AREA)
                    frame = cv2.cvtColor(frame, cv2.COLOR_BGRA2BGR)

                    # 2. DROP QUALITY: 60 is too high for UDP.
                    # 30 keeps it legible but drastically reduces file size.
                    _, buffer = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 30])
                    b64_str = base64.b64encode(buffer).decode('utf-8')

                    # 3. SAFETY CHECK: Ensure the packet is under the absolute UDP limit (~65KB).
                    # If it's too big, drop the frame here instead of crashing the socket.
                    if len(b64_str) < 65000:
                        self.client.send_video_udp(b64_str)
                    else:
                        print(f"Frame dropped: Payload too large ({len(b64_str)} bytes)")

                    # Give the network a tiny breathing room between frames (~12 FPS)
                    time.sleep(0.08)

                except Exception as e:
                    print(f"Capture Error: {e}")
                    time.sleep(1)

    def close(self):
        if self.presenter == self.client.client_id:
            self.client.send_packet("VDO_RELEASE:")

        self.is_running = False
        self.is_capturing = False
        self.client.request_menu_return()

    def destroy(self):
        self.is_running = False
        self.is_capturing = False
        self.frame.destroy()