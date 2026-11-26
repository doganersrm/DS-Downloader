import sys,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import app
app.App.worker=lambda self:self.events.put(('ready',None))
a=app.App();a.update()
# Manual single click opens mini after double-click window; double opens full.
a.tray_click();a.after(650,a.quit);a.mainloop();assert a.mini is not None
assert a.mini.winfo_width()==256
assert a.mini.overrideredirect()
a.close_mini();a.tray_click();a.tray_click();a.update();assert a.mini is None
# Browser notification even for an immediate completion, and automatic hide.
gid='0000000000000001';d={'gid':gid,'status':'complete','totalLength':'50','completedLength':'50','downloadSpeed':'0','files':[{'path':'done.zip'}]}
a.refresh({gid:d});a.events.put(('browser_added',[gid]));a.after(300,a.quit);a.mainloop();assert a.mini is not None and gid in a._mini_widgets
assert 'Tamamlandı' in a._mini_widgets[gid][1].cget('text')
a.after(5500,a.quit);a.mainloop();assert a.mini is None
# Settings custom chrome, context menu cleanup.
a.preferences();a.update();assert a._settings_window.overrideredirect();a._settings_window.destroy()
a.show_context(100,350,tray=True);a.update();assert a._context is not None
menu=a._context.winfo_children()[0];assert not any(isinstance(c,app.RoundedButton) for c in menu.winfo_children());assert len([c for c in menu.winfo_children() if isinstance(c,app.tk.Button)])==5
a.close_context();a.destroy()
print('Single/double click, compact notification, completed item, auto hide, settings, custom menu passed')
