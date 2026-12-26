"""Optional local service picker, only run when requested by the computer owner."""
import http.client
import os
import json
import director

SERVICES = [(11434, "Ollama"), (1234, "LM Studio")]

def discover(port):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=2.5)
    try:
        c.request("GET", "/v1/models", headers={"Accept":"application/json"})
        res = c.getresponse()
        if res.status != 200:
            return [], "服务未就绪或需要授权"
        data = json.loads(res.read(256*1024)).get("data", [])
        ids = [v.get("id") for v in data if isinstance(v,dict)]
        valid = [s for s in ids if isinstance(s,str) and 0<len(s)<=200
                and s.isprintable() and not any(x in s.lower() for x in
                ("embed","rerank","cloud","whisper","tts","moderation"))]
        return valid, f"发现 {len(valid)} 个候选" if valid else "在线，无聊天模型"
    except (OSError, http.client.HTTPException, ValueError, AttributeError, TypeError):
        return [], "未连接"
    finally:
        c.close()

def models(port):
    return discover(port)[0]


def configure(port=None, name=None):
    for k in ("TABLE_API_KEY","TABLE_MODEL","TABLE_BASE_URL"):
        os.environ.pop(k,None)
    if name and port in [p for p,_ in SERVICES]:
        os.environ["TABLE_BASE_URL"] = f"http://127.0.0.1:{port}/v1"
        os.environ["TABLE_MODEL"] = name


def probe():
    import cast
    result = director.generate("speak",cast.TOPICS[0][0],[],cast.PERSONAS)
    return len(result), director.last_error()


def choose():
    print("只检查本机 127.0.0.1 的 11434 和 1234 端口。请选择已安装且在本机推理的聊天模型。")
    print("不要选择会把发言转给远程服务的模型或代理。程序不会替你下载模型。")
    choices = [(port, service, model) for port,service in SERVICES for model in models(port)]
    for i,(port,service,model) in enumerate(choices,1):
        print(f'  {i}   {service}  ·  {model}')
    if not choices:
        print("没有找到聊天模型。可先打开本地模型服务，或使用规则模式。")
        return False
    try:
        index = int(input("输入模型序号后按回车，输入 0 退出  ").strip())
    except (ValueError,EOFError,KeyboardInterrupt):
        return False
    if not 1<=index<=len(choices):
        return False
    port,_,name = choices[index-1]
    os.environ['TABLE_BASE_URL'] = f'http://127.0.0.1:{port}/v1'
    os.environ['TABLE_MODEL'] = name
    os.environ.pop('TABLE_API_KEY',None)
    return True

if __name__=='__main__':
    from launcher import main
    main()
