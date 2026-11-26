import sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import app
from unittest.mock import patch
app.App.worker=lambda self:self.events.put(('ready',None))
a=app.App();a.update();a.ready=True
def descendants(w):
    for child in w.winfo_children():
        yield child;yield from descendants(child)
with tempfile.TemporaryDirectory() as folder:
    path=str(Path(folder)/'ubuntu.iso');gid='0000000000000001'
    d={'gid':gid,'status':'paused','totalLength':'100','completedLength':'30','downloadSpeed':'0','files':[{'path':path}]}
    a.refresh({gid:d});a.update();a.show_mini();a.update()
    a._mini_widgets[gid][3].invoke();a.update();w=a._dialog
    check=next(c for c in descendants(w) if isinstance(c,app.tk.Checkbutton))
    assert a.getvar(check.cget('variable')) in (0,'0',False)
    assert w.overrideredirect();assert a.mini is not None
    next(c for c in descendants(w) if isinstance(c,app.RoundedButton) and c._text=='İndirmeyi iptal et').invoke()
    assert a.commands.get_nowait()==('action','cancel',gid)
    a.pending_actions.clear();a.update_mini();a._mini_widgets[gid][3].invoke();a.update();w=a._dialog
    check=next(c for c in descendants(w) if isinstance(c,app.tk.Checkbutton));check.invoke()
    next(c for c in descendants(w) if isinstance(c,app.RoundedButton) and c._text=='İndirmeyi iptal et').invoke()
    assert a.commands.get_nowait()==('action','cancel',gid,path)
    a.pending_actions.clear();a.close_mini();a.selected_action('cancel');a.update();assert a._dialog is not None
    a._dialog.event_generate('<Escape>');a.update();assert a.commands.empty()
    folder_btn=next(c for c in descendants(a) if isinstance(c,app.RoundedButton) and c._text=='Klasör')
    a.browser_folder=folder
    with patch('app.subprocess.Popen') as popen:
        folder_btn.invoke();popen.assert_called_once_with(['xdg-open',folder])
a.destroy();print('Mini cancel, default keep, optional delete, main cancel and folder button passed')
