import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import app
app.App.worker=lambda self:self.events.put(('ready',None))
a=app.App()
result=[]
def check():
    result.append(a.ready)
    a.destroy()
a.after(900,check)
a.mainloop()
assert result==[True],result
print('Deferred startup and UI heartbeat passed; safe mode:',app.SAFE_MODE)
