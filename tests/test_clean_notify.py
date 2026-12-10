"""Clean button (finished rows only, files kept) and clicking the completion notification."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import app
from unittest.mock import patch, MagicMock
app.App.worker=lambda self:self.events.put(('ready',None))
a=app.App();a.update();a.ready=True
def item(i,status):
    gid=f'{i:016x}';return gid,{'gid':gid,'status':status,'totalLength':'10','completedLength':'10' if status=='complete' else '3','downloadSpeed':'0','connections':'1','files':[{'path':f'/tmp/f{i}.zip'}]}
items=dict([item(1,'active'),item(2,'complete'),item(3,'error'),item(4,'paused'),item(5,'complete')])
a.refresh(items);a.update()
# Clean: only complete/error/removed, confirmed first, sent as one worker command.
a.confirm_clean();a.update();texts=' '.join(w.cget('text') for w in a._dialog.winfo_children()[0].winfo_children()[0].winfo_children() if isinstance(w,app.tk.Label))
assert '2 tamamlanan ve 1 hatalı' in texts and 'dosyalar silinmez' in texts,texts
a._dialog.event_generate('<Escape>');a.update();assert a.commands.empty()
a.clean(a.finished_items());cmd=a.commands.get_nowait();assert cmd[0]=='clear_finished' and sorted(cmd[1])==['0000000000000002','0000000000000003','0000000000000005'],cmd
a.events.put(('cleaned',3));a.consume();assert a.status.get()=='3 kayıt temizlendi'
# Nothing to clean: explains instead of asking.
a.refresh(dict([item(1,'active')]));a.update();a.confirm_clean();a.update();assert not a._dialog._confirm;a._dialog.destroy();a._dialog=None
# Completion notification: one file -> folder with that file; click opens it.
a.tray=MagicMock();a.tray_ready=True;a.last_completed=set()
a.refresh(dict([item(1,'active'),item(7,'complete')]));a.update()
title,text=a.tray.notify.call_args[0];assert title=='f7.zip' and 'tıkla' in text and a._balloon==('file','0000000000000007')
with patch.object(a,'open_item_folder') as opener:
    a.events.put(('tray','balloon'));a.consume();opener.assert_called_once_with('0000000000000007')
    a.events.put(('tray','balloon'));a.consume();assert opener.call_count==1   # one click, one action
# Several at once: one notification.
a.refresh(dict([item(7,'complete'),item(8,'complete'),item(9,'complete')]));a.update()
assert a.tray.notify.call_args[0][0]=='2 indirme tamamlandı' and a._balloon[0]=='file'
a.tray=None;a.destroy();print('Clean finished rows and notification click to folder passed')
