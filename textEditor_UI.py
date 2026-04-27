import tkinter as tk


class TextEditorUI:
    def __init__(self, root, client):
        self.root, self.client = root, client
        self.root.title("Text Editor")

        self.toolbar = tk.Frame(root, bg="#eeeeee")
        self.toolbar.pack(side=tk.TOP, fill=tk.X)
        tk.Button(self.toolbar, text="⬅ Back", command=client.request_menu_return).pack(side=tk.LEFT)

        self.text_area = tk.Text(self.root, undo=True, font=("Consolas", 12))
        self.text_area.pack(fill=tk.BOTH, expand=True)

        self.is_receiving = False
        self.last_synced_text = ""
        self.sync_timer = None

        # Bind typing, pasting, and cutting
        self.text_area.bind("<KeyRelease>", self.trigger_sync)
        self.text_area.bind("<<Paste>>", self.trigger_sync_delayed)
        self.text_area.bind("<<Cut>>", self.trigger_sync_delayed)

    def trigger_sync_delayed(self, event=None):
        """Paste/Cut events fire BEFORE the text widget updates. We wait 10ms."""
        self.root.after(10, self.trigger_sync)

    def trigger_sync(self, event=None):
        """Debounces the typing so we only sync 300ms AFTER they stop typing."""
        if self.is_receiving: return

        if self.sync_timer:
            self.root.after_cancel(self.sync_timer)

        self.sync_timer = self.root.after(300, self.send_text)

    def send_text(self):
        if self.is_receiving: return

        # Get current text (stripping Tkinter's automatic trailing newline)
        current_text = self.text_area.get("1.0", tk.END)[:-1]

        # THE MAGIC LOCK: Only send if the text actually changed!
        if current_text != self.last_synced_text:
            self.last_synced_text = current_text
            try:
                self.client.send_packet(f"TXT:{current_text}")
            except Exception as e:
                print(f"[Editor Sync Error]: {e}")

    def sync_text(self, content):
        """Safely receives text from the server without jumping the screen."""
        # If the server sends us what we already have, ignore it.
        if content == self.text_area.get("1.0", tk.END)[:-1]:
            return

        self.is_receiving = True
        self.last_synced_text = content

        try:
            # 1. Save exact cursor and scroll position
            cursor_pos = self.text_area.index(tk.INSERT)
            scroll_pos = self.text_area.yview()

            # 2. Swap the text cleanly
            self.text_area.delete("1.0", tk.END)
            self.text_area.insert("1.0", content)

            # 3. Restore cursor and scroll
            self.text_area.mark_set(tk.INSERT, cursor_pos)
            self.text_area.yview_moveto(scroll_pos[0])
        except Exception:
            pass

        # Unlock the receiver after a tiny delay
        self.root.after(50, self.unlock_receiver)

    def unlock_receiver(self):
        self.is_receiving = False

    def destroy(self):
        self.toolbar.destroy()
        self.text_area.destroy()