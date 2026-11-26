import sys,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import app
from PIL import ImageGrab
app.App.worker=lambda self:self.events.put(('ready',None))
a=app.App();a.update();a.ready=True
gid='0000000000000001'; d={'gid':gid,'status':'active','totalLength':'100','completedLength':'30','downloadSpeed':'5','files':[{'path':'ubuntu-desktop.iso'}]}
a.refresh({gid:d});a.update();a.show_mini();a.update()
btn=a._mini_widgets[gid][2];btn.hover(True);a.update();assert btn._hover;btn.press();assert btn._pressed
btn.release(type('Event',(),{'x':5,'y':5})());assert gid in a.pending_actions;assert btn._state=='disabled';assert not a.request_action('pause',gid,'mini');assert a.commands.qsize()==1
assert 'Duraklatılıyor' in a._mini_widgets[gid][1].cget('text')
a.events.put(('action_result',(gid,'pause','timed out')));a.consume();a.update();assert gid not in a.pending_actions;assert a.mini_notice.winfo_ismapped();assert 'zamanında' in a.mini_notice.cget('text');assert a._dialog is None
if '--capture' in sys.argv:
    w=a.mini;w.update();x,y=w.winfo_rootx(),w.winfo_rooty();ImageGrab.grab(bbox=(x,y,x+w.winfo_width(),y+w.winfo_height())).save('/mnt/data/DS_Downloader_v5_4_Mini_Uyari.png')
a.close_mini();a.tree.selection_set(gid);a.selected_action('cancel');a.update();w=a._dialog;assert w and w.overrideredirect();assert w._confirm
if '--capture' in sys.argv:
    w.update();x,y=w.winfo_rootx(),w.winfo_rooty();ImageGrab.grab(bbox=(x,y,x+w.winfo_width(),y+w.winfo_height())).save('/mnt/data/DS_Downloader_v5_4_Onay.png')
w.event_generate('<Escape>');a.update();assert not w.winfo_exists();assert a.commands.qsize()==1
# completed job disables cancel/pause and never asks for cancellation
new={**d,'status':'complete'};a.refresh({gid:new});a.update();assert a.cancel_btn._state=='disabled';assert a.toggle_btn._state=='disabled';a.selected_action('cancel');assert a._dialog is None
a.destroy();print('Hover, press, pending state, duplicate command blocking, inline timeout, custom confirmation and invalid action tests passed')
