"""Private-bus stand-in for systemd. It starts nothing and tells GNOME Shell that each unit is ready."""
from gi.repository import Gio, GLib

XML = """<node><interface name="org.freedesktop.systemd1.Manager">
<method name="GetUnit"><arg type="s" direction="in"/><arg type="o" direction="out"/></method>
<method name="StartUnit"><arg type="s" direction="in"/><arg type="s" direction="in"/><arg type="o" direction="out"/></method>
<method name="StopUnit"><arg type="s" direction="in"/><arg type="s" direction="in"/><arg type="o" direction="out"/></method>
<method name="Subscribe"/>
<signal name="JobRemoved"><arg type="u"/><arg type="o"/><arg type="s"/><arg type="s"/></signal>
</interface></node>"""
PATH, NAME, jobs = "/org/freedesktop/systemd1", "org.freedesktop.systemd1.Manager", iter(range(1, 10**6))


def called(bus, sender, path, iface, method, args, inv):
    if method == "Subscribe":
        inv.return_value(None)
    elif method == "GetUnit":
        inv.return_value(GLib.Variant("(o)", (f"{PATH}/unit/x",)))
    else:
        n = next(jobs)
        inv.return_value(GLib.Variant("(o)", (f"{PATH}/job/{n}",)))
        GLib.timeout_add(50, lambda: bus.emit_signal(None, PATH, NAME, "JobRemoved", GLib.Variant(
            "(uoss)", (n, f"{PATH}/job/{n}", args[0], "done"))) and False)


info = Gio.DBusNodeInfo.new_for_xml(XML).interfaces[0]
Gio.bus_own_name(Gio.BusType.SESSION, "org.freedesktop.systemd1", Gio.BusNameOwnerFlags.NONE,
                 lambda bus, _: bus.register_object(PATH, info, called, None, None), None, None)
GLib.MainLoop().run()
