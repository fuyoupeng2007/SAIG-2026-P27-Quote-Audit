from backend.main import app
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pathlib import Path
import os,sys,time,threading,socket,webbrowser,uvicorn
from urllib.request import build_opener,ProxyHandler
os.chdir(Path(__file__).resolve().parent)
app.mount('/assets',StaticFiles(directory='ui/assets'))
@app.get('/')
@app.get('/order/27')
def main():return FileResponse('ui/index.html')
@app.get('/ping')
def ping():return {'saig_order':27}
port=18727
url=f'http://127.0.0.1:{port}'
def probe():
    try:
        return b'saig_order' in build_opener(ProxyHandler({})).open(url+'/ping',timeout=.5).read()
    except OSError:return False
def show():
    for i in range(60):
        if probe():
            if '--quiet' not in sys.argv:webbrowser.open(url+'/order/27')
            return
        time.sleep(.25)
if __name__=='__main__':
    if probe():show()
    else:
        threading.Thread(target=show,daemon=True).start()
        print(url+'/order/27')
        uvicorn.run(app,host='127.0.0.1',port=port,access_log=False)
