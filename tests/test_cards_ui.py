"""Card list, stat tiles and mini panel cards (v5.7 visual refresh)."""
import sys, time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import app, ui_cards
from unittest.mock import patch
app.App.worker=lambda self:self.events.put(('ready',None))

# Pure helpers
assert ui_cards.duration(346)=='5 dk 46 sn' and ui_cards.duration(12)=='12 sn' and ui_cards.duration(3*3600+720)=='3 sa 12 dk' and ui_cards.duration(None)==''
assert ui_cards.file_type('a.ISO')[0]=='ISO' and ui_cards.file_type('x.tar.gz')[0]=='TAR' and ui_cards.file_type('noext')[0]=='•••'
assert ui_cards.mix('#ffffff','#000000',.5)=='#808080'

a=app.App();a.geometry('820x540+50+50');a.update();a.ready=True
tree=a.tree
# Empty state draws an invitation, not rows.
a.refresh({});a.update();texts=[tree.canvas.itemcget(i,'text') for i in tree.canvas.find_all() if tree.canvas.type(i)=='text']
assert 'Henüz indirme yok' in texts,texts
def item(i,status,total=1000,done=400,speed=100,name=None):
    gid=f'{i:016x}';return gid,{'gid':gid,'status':status,'totalLength':str(total),'completedLength':str(done),'downloadSpeed':str(speed),'connections':'8','files':[{'path':'/tmp/'+(name or f'f{i}.zip')}]}
items=dict([item(1,'active'),item(2,'paused',speed=0),item(3,'complete',done=1000,speed=0),item(4,'error',speed=0)])
items['0000000000000004']['errorMessage']='HTTP 404'
a.refresh(items);a.update()
assert tree.get_children()==tuple(items) and tree.selection()==('0000000000000001',)
# Meta lines and stat tiles
assert '6 sn kaldı' in a.describe(items['0000000000000001'])['meta']
assert a.describe(items['0000000000000004'])['meta']=='HTTP 404'
assert a.stat_active.value=='1' and '1 duraklatıldı' in a.stat_active.sub and a.stat_left.value!='—'
assert a.filter_buttons['all'].cget('text')=='Tümü  4' and a.filter_buttons['complete'].cget('text')=='Bitenler  1'
# Inline action hit-boxes per status
acts={}
for x1,y1,x2,y2,gid,action in tree._hits:acts.setdefault(gid,[]).append(action)
assert acts['0000000000000001']==['cancel','pause'] and acts['0000000000000002']==['cancel','resume']
assert acts['0000000000000003']==['clear','folder'] and acts['0000000000000004']==['clear'],acts
def press(gid,action):
    x1,y1,x2,y2,*_=next(h for h in tree._hits if h[4]==gid and h[5]==action)
    tree._click(type('E',(),{'x':(x1+x2)/2,'y':(y1+y2)/2})())
press('0000000000000001','pause');assert a.commands.get_nowait()==('action','pause','0000000000000001')
a.update();assert 'Duraklatılıyor' in a.describe(items['0000000000000001'])['meta'];assert not any(h[4]=='0000000000000001' for h in tree._hits)
a.pending_actions.clear()
press('0000000000000002','cancel');a.update();assert a._dialog is not None and a._dialog._confirm;a._dialog.event_generate('<Escape>');a.update()
with patch.object(a,'open_item_folder') as opener:
    press('0000000000000003','folder');opener.assert_called_once_with('0000000000000003')
press('0000000000000004','clear');assert a.commands.get_nowait()==('action','clear','0000000000000004');a.pending_actions.clear()
# Row click selects; keyboard moves selection.
gid3='0000000000000003';y=next(h for h in tree._hits if h[4]==gid3)[1]
tree._click(type('E',(),{'x':60,'y':y})());assert tree.selection()==(gid3,) and a.toggle_btn._state=='disabled'
tree._step(-1);assert tree.selection()==('0000000000000002',) and a.toggle_btn._text=='Devam et'
# 1000 history rows: virtualised drawing stays fast; scrolling and right-click hit-test follow offset.
big=dict(item(i,'complete',done=1000,speed=0) for i in range(1000))
t=time.perf_counter();a.refresh(big);a.update();dt=time.perf_counter()-t
assert dt<0.5,dt;assert len(tree.canvas.find_all())<400
tree.offset=70*500;tree.redraw();row=tree.identify_row(5);assert row==f'{500:016x}',row
tree._wheel(type('E',(),{'num':4,'delta':0})());assert tree.offset<70*500
# Mini panel uses rounded cards with canvas progress bars and keeps the test hooks.
a.refresh(items);a.show_mini();a.update()
bar,lbl,btn,cancel=a._mini_widgets['0000000000000001'];assert isinstance(bar,ui_cards.ProgressBar) and round(bar['value'])==40
assert 'kaldı' not in lbl.cget('text') and 'sn' in lbl.cget('text')
assert any(isinstance(c,ui_cards.RoundedPanel) for c in a.mini_rows.winfo_children())
a.close_mini();a.destroy();print('Card list, inline actions, stat tiles, virtual scrolling and mini cards passed')
