import sys,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import app
from unittest.mock import patch
app.App.worker=lambda self:self.events.put(('ready',None))
a=app.App();a.geometry('790x410+100+100');a.update();a.ready=True

def descendants(w):
    for c in w.winfo_children():yield c;yield from descendants(c)

def loop(ms=300):a.after(ms,a.quit);a.mainloop()

settings=next(c for c in descendants(a) if isinstance(c,app.RoundedButton) and c._icon=='settings')
settings.invoke();loop();w=a._settings_window
assert w.winfo_ismapped() and w.overrideredirect()
assert abs((w.winfo_rootx()+w.winfo_width()/2)-(a.winfo_rootx()+a.winfo_width()/2))<=2
assert abs((w.winfo_rooty()+w.winfo_height()/2)-(a.winfo_rooty()+a.winfo_height()/2))<=2
assert any(c.cget('text')=='Ayarlar' and c.bind('<B1-Motion>') for c in descendants(w) if isinstance(c,app.tk.Label))
settings.invoke();assert a._settings_window is w
with patch('app.integration.register'),patch('app.integration.open_extensions') as opener:
    a.connect_browser('edge',w);a.update();opener.assert_called_once_with('edge');assert a._dialog and 'edge://extensions' in ''.join(c.cget('text') for c in descendants(a._dialog) if isinstance(c,app.tk.Label))
a._dialog.destroy();a._dialog=None;a.close_settings()
assert not any(isinstance(c,app.RoundedButton) and c._icon=='more' for c in descendants(a))
# Old cancelled entries can be cleaned without passing a disk path.
gid='0000000000000001';d={'gid':gid,'status':'removed','completedLength':'10','totalLength':'100','downloadSpeed':'0','files':[{'path':'test.iso'}]}
a.refresh({gid:d});a.update();a.show_context(300,300);a.update()
texts=[c.cget('text') for c in descendants(a._context) if isinstance(c,app.tk.Button)]
assert 'Klasörü aç' not in texts and 'İptal edilen kayıtları temizle' in texts
a.clear_cancelled();assert a.commands.get_nowait()==('action','clear',gid);a.pending_actions.clear();a.close_context()
# Actual minimize/restore under a window manager. No engine close command.
a.minimize_window();loop();assert a.state()=='iconic',a.state();assert not a.hidden and a.commands.empty()
a.deiconify();loop(700);assert a.state()=='normal' and a.overrideredirect() and not a._minimized_to_taskbar,(a.state(),a.overrideredirect(),a._minimized_to_taskbar,a.winfo_ismapped())
# X hides to tray rather than exiting; restore still works.
a.tray_ready=True;a.hide_window();loop();assert a.state()=='withdrawn' and a.hidden and a.commands.empty()
a.show_window();loop();assert a.state()=='normal' and not a.hidden and a.overrideredirect()
a.destroy();print('Centered one-click settings, drag, Edge guidance, clean context, taskbar minimize/restore and tray hide/restore passed')
