"""
Shipping Label Processor - local web app.

Run:  python app.py      (or use start_windows.bat / start_mac_linux.sh)
Then open http://127.0.0.1:5055 (it opens automatically).

Everything runs on your own computer; nothing is uploaded anywhere.
"""
import datetime
import os
import shutil
import socket
import threading
import time
import traceback
import uuid
import webbrowser

from flask import Flask, abort, jsonify, request, send_from_directory
from werkzeug.utils import secure_filename

import processor

BASE = os.path.dirname(os.path.abspath(__file__))
OUTPUT_DIR = os.path.join(BASE, "output")      # every run gets its own folder here
SIZES = {"4x4": (4, 4), "4x6": (4, 6), "3x5": (3, 5)}
KEEP_DAYS = 14

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 4 * 1024 * 1024 * 1024  # 4 GB of uploads per run

JOBS = {}
LOCK = threading.Lock()


def cleanup_old_runs():
    if not os.path.isdir(OUTPUT_DIR):
        return
    cutoff = time.time() - KEEP_DAYS * 86400
    for name in os.listdir(OUTPUT_DIR):
        p = os.path.join(OUTPUT_DIR, name)
        try:
            if os.path.isdir(p) and os.path.getmtime(p) < cutoff:
                shutil.rmtree(p, ignore_errors=True)
        except OSError:
            pass


def run_job(job_id, pdfs, size_key, mapping_path, job_dir):
    job = JOBS[job_id]
    try:
        mapping = {}
        if mapping_path:
            try:
                mapping = processor.load_group_mapping(mapping_path)
            except Exception as e:  # bad mapping file should not stop the run
                job["warnings"].append(f"Group mapping file could not be read and was ignored ({e})")
        w, h = SIZES[size_key]

        def progress(done, total, msg):
            job.update(done=done, total=total, message=msg)

        res = processor.process(pdfs, w, h, job_dir, mapping=mapping, progress=progress, size_label=size_key)
        res["warnings"] = job["warnings"] + res["warnings"]
        job.update(state="done", result=res, message="Finished")
    except Exception as e:
        traceback.print_exc()
        job.update(state="error", message=f"{type(e).__name__}: {e}")
    finally:
        shutil.rmtree(os.path.join(job_dir, "uploads"), ignore_errors=True)  # keep only the results


@app.route("/")
def index():
    return INDEX_HTML


@app.route("/favicon.ico")
def favicon():
    return "", 204


@app.route("/start", methods=["POST"])
def start():
    files = [f for f in request.files.getlist("pdfs") if f and f.filename]
    size_key = request.form.get("size", "4x4")
    if size_key not in SIZES:
        return jsonify(error="Unknown output size."), 400
    if not files:
        return jsonify(error="Please choose at least one PDF."), 400
    job_id = uuid.uuid4().hex[:10]
    stamp = datetime.datetime.now().strftime("%Y-%m-%d_%H%M%S")
    job_dir = os.path.join(OUTPUT_DIR, f"{stamp}_{job_id}")
    up_dir = os.path.join(job_dir, "uploads")
    os.makedirs(up_dir, exist_ok=True)
    pdfs = []
    for i, f in enumerate(files):
        name = secure_filename(f.filename) or f"file{i}.pdf"
        if not name.lower().endswith(".pdf"):
            continue
        path = os.path.join(up_dir, f"{i:03d}_{name}")
        f.save(path)
        pdfs.append((path, f.filename))
    if not pdfs:
        shutil.rmtree(job_dir, ignore_errors=True)
        return jsonify(error="None of the selected files are PDFs."), 400
    mapping_path = None
    mf = request.files.get("mapping")
    if mf and mf.filename:
        mapping_path = os.path.join(up_dir, "mapping_" + secure_filename(mf.filename))
        mf.save(mapping_path)
    with LOCK:
        JOBS[job_id] = dict(state="running", done=0, total=1, message="Starting…", result=None,
                            warnings=[], dir=job_dir)
    threading.Thread(target=run_job, args=(job_id, pdfs, size_key, mapping_path, job_dir), daemon=True).start()
    return jsonify(job=job_id)


@app.route("/status/<job_id>")
def status(job_id):
    job = JOBS.get(job_id)
    if not job:
        abort(404)
    return jsonify({k: v for k, v in job.items() if k != "dir"})


@app.route("/download/<job_id>/<kind>")
def download(job_id, kind):
    job = JOBS.get(job_id)
    if not job or job["state"] != "done" or kind not in ("pdf", "xlsx"):
        abort(404)
    return send_from_directory(job["dir"], job["result"][kind], as_attachment=True)


INDEX_HTML = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Label Processor</title>
<style>
:root{--bg:#f4f6f9;--card:#fff;--ink:#1c2430;--muted:#6b7686;--line:#d9dee6;--accent:#1f6feb;--accent-ink:#fff;--ok:#1a7f4b;--bad:#c0392b;--warn:#9a6700}
@media (prefers-color-scheme:dark){:root{--bg:#12161c;--card:#1b2129;--ink:#e8ecf1;--muted:#93a0b2;--line:#2c3541;--accent:#4c8dff;--accent-ink:#0b1220;--ok:#46c37b;--bad:#ff7b6b;--warn:#e3b341}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
main{max-width:760px;margin:0 auto;padding:28px 16px 60px}
h1{font-size:24px;margin:0 0 4px}
.sub{color:var(--muted);margin:0 0 22px}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:18px 20px;margin-bottom:16px}
.card h2{font-size:15px;margin:0 0 12px;display:flex;align-items:center;gap:10px}
.num{width:24px;height:24px;border-radius:50%;background:var(--accent);color:var(--accent-ink);font-size:13px;display:inline-flex;align-items:center;justify-content:center}
#drop{border:2px dashed var(--line);border-radius:10px;padding:26px 12px;text-align:center;cursor:pointer;color:var(--muted);transition:.15s}
#drop.over{border-color:var(--accent);background:rgba(31,111,235,.07);color:var(--ink)}
#drop b{color:var(--ink)}
ul#files{list-style:none;margin:12px 0 0;padding:0;max-height:210px;overflow:auto}
#files li{display:flex;justify-content:space-between;gap:10px;padding:6px 10px;border-radius:8px;font-size:14px}
#files li:nth-child(odd){background:rgba(127,127,127,.08)}
#files .nm{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
#files .sz{color:var(--muted);white-space:nowrap}
#files button{border:0;background:none;color:var(--bad);cursor:pointer;font-size:16px;padding:0 4px}
.count{color:var(--muted);font-size:13px;margin-top:8px}
.sizes{display:flex;gap:12px;flex-wrap:wrap}
.size{flex:1;min-width:140px;border:2px solid var(--line);border-radius:10px;padding:12px;cursor:pointer;display:flex;align-items:center;gap:12px}
.size input{display:none}
.size.sel{border-color:var(--accent);background:rgba(31,111,235,.07)}
.shape{background:var(--line);border:2px solid var(--muted);border-radius:3px;flex:none}
.size.sel .shape{border-color:var(--accent)}
.size b{display:block;font-size:16px}
.size span{color:var(--muted);font-size:13px}
details summary{cursor:pointer;color:var(--muted)}
details input{margin-top:10px}
button.go{width:100%;padding:14px;border:0;border-radius:10px;background:var(--accent);color:var(--accent-ink);font-size:16px;font-weight:600;cursor:pointer}
button.go:disabled{opacity:.45;cursor:not-allowed}
.bar{height:12px;background:var(--line);border-radius:6px;overflow:hidden;margin:10px 0 6px}
.bar>div{height:100%;width:0;background:var(--accent);transition:width .25s}
.msg{color:var(--muted);font-size:13px;word-break:break-all}
.err{color:var(--bad)}
.dl{display:flex;gap:12px;flex-wrap:wrap;margin:14px 0}
.dl a{flex:1;min-width:200px;text-align:center;text-decoration:none;padding:13px;border-radius:10px;font-weight:600;border:2px solid var(--accent);color:var(--accent)}
.dl a.main{background:var(--accent);color:var(--accent-ink)}
.stats{display:flex;gap:10px;flex-wrap:wrap;margin:6px 0}
.stat{background:rgba(127,127,127,.1);border-radius:8px;padding:6px 12px;font-size:14px}
.warn{color:var(--warn);font-size:13px;margin:8px 0 0;padding-left:18px}
.hidden{display:none}
.link{background:none;border:0;color:var(--accent);cursor:pointer;font-size:14px;padding:0}
</style>
</head>
<body>
<main>
  <h1>Label Processor</h1>
  <p class="sub">Sort, crop and merge Meesho, Snapdeal and Flipkart shipping labels. Everything runs on this computer.</p>

  <div id="setup">
    <div class="card">
      <h2><span class="num">1</span> Select the shipping label PDFs</h2>
      <div id="drop"><b>Click to choose</b> or drag &amp; drop PDF files here<br><small>You can pick many files at once</small></div>
      <input id="pick" type="file" accept=".pdf,application/pdf" multiple hidden>
      <ul id="files"></ul>
      <div class="count" id="count"></div>
    </div>

    <div class="card">
      <h2><span class="num">2</span> Output label size (inches)</h2>
      <div class="sizes" id="sizes">
        <label class="size sel"><input type="radio" name="size" value="4x4" checked><span class="shape" style="width:36px;height:36px"></span><div><b>4 &times; 4</b><span>square</span></div></label>
        <label class="size"><input type="radio" name="size" value="4x6"><span class="shape" style="width:30px;height:44px"></span><div><b>4 &times; 6</b><span>portrait</span></div></label>
        <label class="size"><input type="radio" name="size" value="3x5"><span class="shape" style="width:27px;height:45px"></span><div><b>3 &times; 5</b><span>portrait</span></div></label>
      </div>
      <details style="margin-top:14px">
        <summary>Optional: use my own SKU &rarr; Group Excel file</summary>
        <input id="mapping" type="file" accept=".xlsx,.xlsm">
        <div class="count">Column A = SKU, column B = Group. Matching SKUs use your group; all others are grouped automatically.</div>
      </details>
    </div>

    <button class="go" id="go" disabled>Start processing</button>
  </div>

  <div class="card hidden" id="progress">
    <h2>Working&hellip;</h2>
    <div class="bar"><div id="fill"></div></div>
    <div class="msg" id="pmsg">Uploading…</div>
  </div>

  <div class="card hidden" id="result">
    <h2 style="color:var(--ok)">&#10003; Done</h2>
    <div class="stats" id="stats"></div>
    <div class="dl">
      <a class="main" id="dlpdf" href="#">Download merged labels (PDF)</a>
      <a id="dlxlsx" href="#">Download summary (Excel)</a>
    </div>
    <ul class="warn" id="warns"></ul>
    <div class="count" id="where"></div>
    <p><button class="link" id="again">&larr; Process another batch</button></p>
  </div>

  <div class="card hidden" id="failed">
    <h2 class="err">Something went wrong</h2>
    <div class="msg err" id="emsg"></div>
    <p><button class="link" id="back">&larr; Back</button></p>
  </div>
</main>

<script>
const $ = id => document.getElementById(id);
let files = [];
const fmt = n => n > 1048576 ? (n/1048576).toFixed(1)+' MB' : Math.max(1,Math.round(n/1024))+' KB';

function render(){
  const ul = $('files'); ul.innerHTML = '';
  files.forEach((f,i)=>{
    const li = document.createElement('li');
    li.innerHTML = '<span class="nm"></span><span><span class="sz">'+fmt(f.size)+'</span> <button title="Remove">&times;</button></span>';
    li.querySelector('.nm').textContent = f.name;
    li.querySelector('button').onclick = ()=>{ files.splice(i,1); render(); };
    ul.appendChild(li);
  });
  $('count').textContent = files.length ? files.length+' file'+(files.length>1?'s':'')+' selected' : '';
  $('go').disabled = files.length === 0;
}
function add(list){
  for (const f of list){
    if (!/\.pdf$/i.test(f.name)) continue;
    if (files.some(x=>x.name===f.name && x.size===f.size)) continue;
    files.push(f);
  }
  render();
}
$('drop').onclick = ()=>$('pick').click();
$('pick').onchange = e=>{ add(e.target.files); e.target.value=''; };
['dragenter','dragover'].forEach(ev=>$('drop').addEventListener(ev,e=>{e.preventDefault();$('drop').classList.add('over');}));
['dragleave','drop'].forEach(ev=>$('drop').addEventListener(ev,e=>{e.preventDefault();$('drop').classList.remove('over');}));
$('drop').addEventListener('drop',e=>add(e.dataTransfer.files));
document.querySelectorAll('.size input').forEach(r=>r.onchange=()=>{
  document.querySelectorAll('.size').forEach(l=>l.classList.toggle('sel',l.querySelector('input').checked));
});

function show(id){ ['setup','progress','result','failed'].forEach(x=>$(x).classList.toggle('hidden',x!==id)); }
function fail(msg){ $('emsg').textContent = msg; show('failed'); }

$('go').onclick = ()=>{
  const fd = new FormData();
  files.forEach(f=>fd.append('pdfs', f, f.name));
  fd.append('size', document.querySelector('.size input:checked').value);
  const m = $('mapping').files[0]; if (m) fd.append('mapping', m, m.name);
  show('progress'); $('fill').style.width='0'; $('pmsg').textContent='Uploading…';
  const xhr = new XMLHttpRequest();
  xhr.open('POST','/start');
  xhr.upload.onprogress = e=>{ if(e.lengthComputable){ $('pmsg').textContent='Uploading… '+Math.round(e.loaded/e.total*100)+'%'; } };
  xhr.onerror = ()=>fail('Could not reach the local app. Is the black window still open?');
  xhr.onload = ()=>{
    let r = {}; try{ r = JSON.parse(xhr.responseText); }catch(e){}
    if (xhr.status !== 200) return fail(r.error || 'Upload failed ('+xhr.status+').');
    poll(r.job);
  };
  xhr.send(fd);
};

function poll(job){
  fetch('/status/'+job).then(r=>r.json()).then(s=>{
    if (s.state === 'running'){
      $('fill').style.width = Math.min(99, Math.round(s.done/Math.max(1,s.total)*100))+'%';
      $('pmsg').textContent = s.message;
      setTimeout(()=>poll(job), 600);
    } else if (s.state === 'done'){
      const r = s.result;
      $('stats').innerHTML = '';
      const add = t=>{ const d=document.createElement('div'); d.className='stat'; d.textContent=t; $('stats').appendChild(d); };
      add(r.total+' labels'); add(r.groups+' groups');
      Object.entries(r.by_platform).forEach(([k,v])=>add(k+': '+v));
      $('dlpdf').href = '/download/'+job+'/pdf'; $('dlxlsx').href = '/download/'+job+'/xlsx';
      $('warns').innerHTML=''; (r.warnings||[]).slice(0,30).forEach(w=>{ const li=document.createElement('li'); li.textContent=w; $('warns').appendChild(li); });
      if ((r.warnings||[]).length>30){ const li=document.createElement('li'); li.textContent='…and '+(r.warnings.length-30)+' more (see the Excel file).'; $('warns').appendChild(li); }
      $('where').textContent = 'A copy of both files is also saved in the "output" folder next to the app.';
      show('result');
    } else { fail(s.message || 'Processing failed.'); }
  }).catch(()=>fail('Lost contact with the local app. Is the black window still open?'));
}
$('again').onclick = ()=>{ files=[]; render(); $('mapping').value=''; show('setup'); };
$('back').onclick = ()=>show('setup');
render();
</script>
</body>
</html>
"""


def free_port(start=5055):
    for p in range(start, start + 20):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex(("127.0.0.1", p)) != 0:
                return p
    return start


if __name__ == "__main__":
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    cleanup_old_runs()
    port = free_port()
    url = f"http://127.0.0.1:{port}"
    print("=" * 60)
    print(" Label Processor is running.")
    print(f" Open {url} in your browser (opening it now...).")
    print(" Keep this window open while you work. Close it to stop.")
    print("=" * 60)
    threading.Timer(1.2, lambda: webbrowser.open(url)).start()
    app.run(host="127.0.0.1", port=port, threaded=True, debug=False)
