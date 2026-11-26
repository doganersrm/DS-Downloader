"""Local display smoke test, fake transfer values only; no live downloads."""
import sys, time, os, tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import app
app.App.worker=lambda self: self.events.put(('ready',None))
a=app.App()
items={}
for i,(name,status,total,done,speed,conn) in enumerate([
('ubuntu-desktop.iso','active',5000000000,3200000000,26800000,16),('backup-november.zip','paused',2400000000,780000000,0,0),('tools-x64.exe','complete',123456789,123456789,0,0),('documentation.pdf','waiting',24000000,0,0,0)]):
    gid=f'{i:016x}';items[gid]={'gid':gid,'status':status,'totalLength':str(total),'completedLength':str(done),'downloadSpeed':str(speed),'connections':str(conn),'files':[{'path':name}],'numPieces':'48','bitfield':'ffffffff0000'}
a.samples.extend([900000,2000000,4100000,6500000,5000000,13000000,20000000,16000000,22000000,18000000,26800000]);a.refresh(items);a.update();assert len(a.tree.get_children())==4
a.navigate('active');a.update();assert len(a.tree.get_children())==1
a.navigate('all');a.update();assert len(a.tree.get_children())==4
a.tree.selection_set('0000000000000000');a.show_detail();a.update()
if '--menu' in sys.argv:
    a.show_context(300,350,tray=True);a.update()
elif '--mini' in sys.argv:
    a.withdraw();a.show_mini();a.update();assert a.mini is not None
else:
    a.show_mini();a.update();assert a.mini is not None;a.close_mini();a.update()
if '--capture' in sys.argv:
    from PIL import ImageGrab
    target=a._context if '--menu' in sys.argv else a.mini if '--mini' in sys.argv else a
    target.update(); time.sleep(.2)
    x,y=target.winfo_rootx(),target.winfo_rooty()
    ImageGrab.grab(bbox=(x,y,x+target.winfo_width(),y+target.winfo_height())).save('/mnt/data/DS_Downloader_v5_4_'+('Menu' if '--menu' in sys.argv else 'Tepsi' if '--mini' in sys.argv else 'Arayuz')+'.png')
print('UI smoke test passed',flush=True)
if '--preview' in sys.argv:a.after(5000,a.destroy);a.mainloop()
else:a.destroy()
