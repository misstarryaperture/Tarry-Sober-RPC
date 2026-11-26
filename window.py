import threading
import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, Gtk
from config import load_config, save_config
from detector import get_mode_value, get_sober_activity
from rpc_client import SoberRPCClient


class TarrySoberWindow(Adw.ApplicationWindow):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.set_title("Tarry Sober RPC")
        self.set_default_size(420, 480)
        self.set_resizable(False)
        self._poll_id = None
        self._busy = False
        self._rpc = SoberRPCClient()

        saved = load_config()

        self._setup_actions()
        self.connect("close-request", self._on_close_request)

        toolbar_view = Adw.ToolbarView()
        self.set_content(toolbar_view)

        header = Adw.HeaderBar()
        header.set_show_title(False)

        menu = Gio.Menu()
        menu.append("About Tarry Sober RPC", "win.about")

        menu_button = Gtk.MenuButton()
        menu_button.set_icon_name("open-menu-symbolic")
        menu_button.set_menu_model(menu)
        menu_button.set_tooltip_text("Main Menu")
        header.pack_end(menu_button)

        toolbar_view.add_top_bar(header)

        clamp = Adw.Clamp()
        clamp.set_maximum_size(380)
        clamp.set_margin_top(24)
        clamp.set_margin_bottom(24)
        clamp.set_margin_start(18)
        clamp.set_margin_end(18)
        toolbar_view.set_content(clamp)

        main_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=20)
        main_box.set_valign(Gtk.Align.CENTER)
        clamp.set_child(main_box)

        header_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        header_box.set_halign(Gtk.Align.CENTER)

        title_label = Gtk.Label(label="Tarry Sober RPC")
        title_label.add_css_class("title-1")
        header_box.append(title_label)

        self.small_label = Gtk.Label(label="Ready to listen for Sober")
        self.small_label.add_css_class("dim-label")
        header_box.append(self.small_label)

        main_box.append(header_box)

        group = Adw.PreferencesGroup()
        group.set_description("Paste your Discord Developer Portal Application ID below")
        main_box.append(group)

        self.app_id_entry = Adw.EntryRow()
        self.app_id_entry.set_title("Discord Application ID")
        self.app_id_entry.set_input_purpose(Gtk.InputPurpose.DIGITS)
        self.app_id_entry.set_text(saved["client_id"])
        self.app_id_entry.connect("changed", self._on_config_changed)
        group.add(self.app_id_entry)

        options = Gtk.StringList.new([
            "By Distro",
            "By Kernel",
            "By Session",
        ])

        self.mode_dropdown = Adw.ComboRow()
        self.mode_dropdown.set_title("Display Mode")
        self.mode_dropdown.set_model(options)
        self.mode_dropdown.set_selected(saved["mode_index"])
        self.mode_dropdown.connect("notify::selected", self._on_mode_changed)
        group.add(self.mode_dropdown)

        self.listen_button = Gtk.ToggleButton(label="Start Listening")
        self.listen_button.set_halign(Gtk.Align.CENTER)
        self.listen_button.set_size_request(200, 42)
        self.listen_button.add_css_class("pill")
        self.listen_button.add_css_class("suggested-action")
        self.listen_button.connect("toggled", self._on_listen_toggled)
        main_box.append(self.listen_button)

        self._on_mode_changed(self.mode_dropdown, None)

    def _setup_actions(self):
        about_action = Gio.SimpleAction.new("about", None)
        about_action.connect("activate", self._on_about)
        self.add_action(about_action)

    def _get_selected_mode(self):
        selected_item = self.mode_dropdown.get_selected_item()
        return selected_item.get_string() if selected_item else "By Distro"

    def _on_config_changed(self, _entry):
        save_config(self.app_id_entry.get_text(), self.mode_dropdown.get_selected())

    def _on_mode_changed(self, _combo_row, _param):
        save_config(self.app_id_entry.get_text(), self.mode_dropdown.get_selected())
        mode_text = self._get_selected_mode()
        preview = get_mode_value(mode_text)
        if not self.listen_button.get_active():
            self.small_label.set_label(f"{mode_text}: {preview}")

    def _run_poll_worker(self, client_id, mode_text):
        try:
            mode_value = get_mode_value(mode_text)
            activity = get_sober_activity()
            ok, status_text = self._rpc.update_activity(client_id, activity, mode_text, mode_value)
            if ok:
                display = f"{status_text} • {mode_value}"
            else:
                display = status_text
        finally:
            self._busy = False

        GLib.idle_add(self._apply_poll_result, display)

    def _apply_poll_result(self, text):
        if self.listen_button.get_active():
            self.small_label.set_label(text)
        return False

    def _poll_status(self):
        if not self.listen_button.get_active():
            self._poll_id = None
            return False

        if not self._busy:
            self._busy = True
            client_id = self.app_id_entry.get_text().strip()
            mode_text = self._get_selected_mode()
            threading.Thread(
                target=self._run_poll_worker,
                args=(client_id, mode_text),
                daemon=True,
            ).start()

        return True

    def _on_listen_toggled(self, button):
        if button.get_active():
            app_id = self.app_id_entry.get_text().strip()
            if not app_id:
                self.small_label.set_label("hi there..")
                button.set_active(False)
                return

            save_config(app_id, self.mode_dropdown.get_selected())
            button.set_label("Stop Listening")
            button.remove_css_class("suggested-action")
            button.add_css_class("destructive-action")
            self.app_id_entry.set_sensitive(False)
            self.mode_dropdown.set_sensitive(False)
            self.small_label.set_label("Starting RPC...")
            self._poll_status()
            self._poll_id = GLib.timeout_add_seconds(3, self._poll_status)
        else:
            if self._poll_id is not None:
                GLib.source_remove(self._poll_id)
                self._poll_id = None
            threading.Thread(target=self._rpc.stop, daemon=True).start()
            button.set_label("Start Listening")
            button.remove_css_class("destructive-action")
            button.add_css_class("suggested-action")
            self.app_id_entry.set_sensitive(True)
            self.mode_dropdown.set_sensitive(True)
            self.small_label.set_label("Stopped listening")

    def _on_close_request(self, _win):
        if self._poll_id is not None:
            GLib.source_remove(self._poll_id)
            self._poll_id = None
        self._rpc.stop()
        return False

    def _on_about(self, _action, _param):
        about = Adw.AboutDialog(
            application_name="Tarry Sober RPC",
            application_icon="application-x-executable",
            developer_name="TarryAperture",
            version="0.0.1",
            website="https://github.com/misstarryaperture/Tarry-Sober-RPC",
            comments="A rpc for sober",
        )
        about.present(self)
