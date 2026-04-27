import tkinter as tk


class MainMenuUI:
    def __init__(self, root, client):
        self.client = client
        self.root = root

        self.frame = tk.Frame(root)
        self.frame.pack(expand=True, fill="both")

        self.buttons = {}

        # Check if we are already connected (e.g., returning from a tool)
        if not self.client.is_ready:
            self.show_login_view()
        else:
            self.show_room_view()

    def clear_frame(self):
        """Wipes the current view so we can draw a new one."""
        for widget in self.frame.winfo_children():
            widget.destroy()

    def show_login_view(self):
        """View 1: The Pre-Connection Login Screen"""
        self.clear_frame()
        tk.Label(self.frame, text="Welcome to the Workspace!", font=("Arial", 14, "bold")).pack(pady=(40, 20))

        tk.Label(self.frame, text="Enter your Name:", font=("Arial", 12)).pack(pady=5)
        self.name_entry = tk.Entry(self.frame, font=("Arial", 14), justify="center")
        self.name_entry.pack(pady=10)

        self.status_label = tk.Label(self.frame, text="", fg="red")
        self.status_label.pack()

        tk.Button(self.frame, text="Join Room", command=self.connect_to_room,
                  font=("Arial", 12, "bold"), bg="lightblue", width=15).pack(pady=15)

        # --- NEW EXIT BUTTON (LOGIN VIEW) ---
        tk.Button(self.frame, text="❌ Exit", command=self.root.destroy,
                  font=("Arial", 10), bg="#ffcccc", width=15).pack(pady=5)

    def connect_to_room(self):
        """Passes the username to the backend and triggers the connection."""
        name = self.name_entry.get().strip()
        if name:
            self.status_label.config(text="Connecting to Server...", fg="blue")
            # Tell the client to start connecting!
            self.client.start_connection(name)
        else:
            self.status_label.config(text="Name cannot be empty!", fg="red")

    def show_room_view(self):
        """View 2: The actual Main Menu with tools and the Roster"""
        self.clear_frame()
        tk.Label(self.frame, text="SHARED TEAM WORKSPACE", font=("Arial", 16, "bold")).pack(pady=15)
        tk.Label(self.frame, text=f"Your Name: {self.client.client_id}", fg="gray").pack(pady=5)

        # --- NEW EXIT BUTTON (ROOM VIEW) ---
        # Packed at the bottom of the screen so it stays out of the way of the Roster
        tk.Button(self.frame, text="❌ Exit Application", width=20, bg="#ffcccc", font=("Arial", 10, "bold"),
                  command=self.client.on_closing).pack(side=tk.BOTTOM, pady=20)

        # Tool Choices
        self.buttons = {}
        modes = [("🎨 Canvas Drawing", "canvas"), ("📝 Text Editor", "text"), ("🖥️ Screen Share", "screen")]

        for text, mode in modes:
            btn = tk.Button(self.frame, text=text, width=25, height=2,
                            command=lambda m=mode: self.client.set_mode(m))
            btn.pack(pady=5)
            self.buttons[mode] = btn

        # Roster Display Area
        tk.Label(self.frame, text="Room Roster (Waiting for consensus):", font=("Arial", 10, "bold")).pack(pady=(15, 5))

        self.roster_frame = tk.Frame(self.frame, bg="white", relief=tk.SUNKEN, bd=2)
        self.roster_frame.pack(fill="x", padx=40, pady=5)

        self.update_roster()

    def update_roster(self):
        """Redraws the scoreboard based on the client's live data."""
        if not hasattr(self, 'roster_frame'): return

        for widget in self.roster_frame.winfo_children():
            widget.destroy()

        my_status = f"You ({self.client.client_id}): {self.client.mode or 'Thinking...'}"
        tk.Label(self.roster_frame, text=my_status, bg="white", fg="blue", font=("Arial", 9, "bold")).pack(anchor="w",
                                                                                                           padx=10,
                                                                                                           pady=2)

        for uid, umode in self.client.room_users.items():
            their_status = f"User {uid}: {umode or 'Thinking...'}"
            tk.Label(self.roster_frame, text=their_status, bg="white", fg="black").pack(anchor="w", padx=10, pady=2)

        for mode, btn in self.buttons.items():
            if self.client.mode == mode:
                btn.config(bg="lightblue")
            else:
                btn.config(bg="SystemButtonFace")

    def destroy(self):
        self.frame.destroy()