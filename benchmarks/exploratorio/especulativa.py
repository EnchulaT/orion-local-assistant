"""E26: decodificación especulativa de llama-server (Qwen3.5-4B con Qwen3.5-2B de borrador). Imprime un JSON con velocidad, RAM y tasa de aceptación."""
import subprocess, time, requests, json, sys, os, statistics
os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SRV='./llama.cpp/build/bin/llama-server'
def run(extra, port):
    p=subprocess.Popen([SRV,'-m','models/llm/Qwen3.5-4B-Q4_K_M.gguf','--port',str(port),'-c','4096','-np','1','-t','8','-ngl','0','--no-webui','--jinja',*extra],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    try:
        for _ in range(240):
            try:
                if requests.get(f'http://127.0.0.1:{port}/health',timeout=1).status_code==200: break
            except Exception: pass
            time.sleep(0.5)
        res=[]
        preguntas=['Cuéntame en pocas frases qué puedo hacer un domingo lluvioso.','Explica qué es una fotosíntesis en tres frases.','Dame cinco ideas de nombres para una mascota.','Resume por qué el cielo es azul.']
        for i,q in enumerate(preguntas+preguntas[:1]):
            r=requests.post(f'http://127.0.0.1:{port}/v1/chat/completions',json={'messages':[{'role':'user','content':q}],'max_tokens':100,'temperature':0,'chat_template_kwargs':{'enable_thinking':False}},timeout=300).json()
            t=r.get('timings',{})
            if i>0: res.append((t.get('predicted_per_second'),t.get('draft_n'),t.get('draft_n_accepted')))
        rss=0
        for l in open(f'/proc/{p.pid}/status'):
            if l.startswith('VmRSS'): rss=int(l.split()[1])/1024**2
        return res,rss
    finally:
        p.terminate(); p.wait()
base,rb=run([],8351)
esp,re_=run(['-md','models/llm/Qwen3.5-2B-Q4_K_M.gguf','-ngld','0','--spec-type','draft-simple','--spec-draft-n-max','6'],8352)
v=lambda r:round(statistics.median(x[0] for x in r if x[0]),1)
dn=sum((x[1] or 0) for x in esp); da=sum((x[2] or 0) for x in esp)
print(json.dumps({'base_tok_s':v(base),'base_rss_gb':round(rb,2),'espec_tok_s':v(esp),'espec_rss_gb':round(re_,2),'borrados':dn,'aceptados':da,'tasa':round(da/dn,3) if dn else None}))
