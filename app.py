import base64
import io
import json
import logging
import os
import urllib3
import threading
from flask import Flask, render_template_string, request, jsonify, Response, session
import time

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

from backend import Config, SMCAuth, ConferenceManager, AIDetector, PollManager

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__, static_folder='static', template_folder='templates')
app.secret_key = os.urandom(24)

config = Config()
config.load_ai_config()
auth = SMCAuth(config)
conference_manager = ConferenceManager(config, auth)
detector = AIDetector(config)
poll_manager = PollManager(config, conference_manager, detector)

templates_data = {}

TEMPLATES_FILE = "templates.json"
template_lock = threading.Lock()

def save_templates():
    try:
        with template_lock:
            with open(TEMPLATES_FILE, 'w', encoding='utf-8') as f:
                json.dump(templates_data, f, ensure_ascii=False, indent=2)
        logger.info(f"Templates saved to {TEMPLATES_FILE}")
    except Exception as e:
        logger.error(f"Failed to save templates: {e}")

def load_templates():
    global templates_data
    try:
        with template_lock:
            if os.path.exists(TEMPLATES_FILE):
                with open(TEMPLATES_FILE, 'r', encoding='utf-8') as f:
                    templates_data = json.load(f)
            logger.info(f"Templates loaded from {TEMPLATES_FILE}: {len(templates_data)} templates")
    except Exception as e:
        logger.error(f"Failed to load templates: {e}")
        templates_data = {}

load_templates()

def require_auth(f):
    from functools import wraps
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get('is_auth'):
            return jsonify({"error": "未授权访问", "success": False}), 401
        return f(*args, **kwargs)
    return decorated

HTML_TEMPLATE = '''
<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>SMC 视频轮询监测系统</title>
    <style>
        :root {
            --bg-body: #0f172a;
            --bg-panel: #1e293b;
            --bg-card: #334155;
            --primary: #3b82f6;
            --success: #10b981;
            --danger: #ef4444;
            --warning: #f59e0b;
            --border: #334155;
            --text-main: #f8fafc;
            --text-muted: #94a3b8;
            --text-dim: #64748b;
        }
        
        * { margin: 0; padding: 0; box-sizing: border-box; }
        
        body { 
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; 
            background: var(--bg-body); 
            min-height: 100vh; 
            color: var(--text-main); 
        }
        
        ::-webkit-scrollbar { width: 6px; height: 6px; }
        ::-webkit-scrollbar-track { background: var(--bg-body); }
        ::-webkit-scrollbar-thumb { background: var(--bg-card); border-radius: 4px; }
        ::-webkit-scrollbar-thumb:hover { background: var(--text-muted); }
        
        .container { max-width: 1600px; margin: 0 auto; padding: 20px; }
        
        header { 
            text-align: center; 
            padding: 20px 0; 
            border-bottom: 1px solid var(--border); 
            margin-bottom: 20px; 
        }
        
        header h1 { 
            font-size: 24px; 
            font-weight: 600; 
            color: var(--text-main); 
        }
        
        .section { 
            background: var(--bg-panel); 
            border-radius: 12px; 
            padding: 20px; 
            margin-bottom: 20px; 
            border: 1px solid var(--border); 
            box-shadow: 0 4px 6px -1px rgba(0,0,0,0.1); 
        }
        
        .section h2 { 
            font-size: 16px; 
            font-weight: 500; 
            margin-bottom: 16px; 
            color: var(--primary); 
        }
        
        .btn { 
            padding: 8px 16px; 
            border: none; 
            border-radius: 6px; 
            cursor: pointer; 
            font-size: 13px; 
            font-weight: 500; 
            transition: all 0.2s ease; 
        }
        
        .btn-primary { background: var(--primary); color: #fff; }
        .btn-primary:hover { filter: brightness(1.1); box-shadow: 0 4px 12px rgba(59,130,246,0.4); }
        
        .btn-success { background: var(--success); color: #fff; }
        .btn-success:hover { filter: brightness(1.1); box-shadow: 0 4px 12px rgba(16,185,129,0.4); }
        
        .btn-danger { background: var(--danger); color: #fff; }
        .btn-danger:hover { filter: brightness(1.1); box-shadow: 0 4px 12px rgba(239,68,68,0.4); }
        
        .btn-warning { background: var(--warning); color: #000; }
        .btn-warning:hover { filter: brightness(1.1); box-shadow: 0 4px 12px rgba(245,158,11,0.4); }
        
        .btn-secondary { background: var(--bg-card); color: var(--text-main); }
        .btn-secondary:hover { background: var(--text-dim); }
        
        .btn-sm { padding: 4px 10px; font-size: 12px; }
        
        .form-group { margin-bottom: 12px; }
        .form-group label { display: block; margin-bottom: 6px; font-size: 13px; color: var(--text-muted); }
        
        .form-control { 
            width: 100%; 
            padding: 10px; 
            background: var(--bg-body); 
            border: 1px solid var(--border); 
            border-radius: 6px; 
            color: var(--text-main); 
            font-size: 13px; 
            transition: all 0.2s ease;
        }
        
        .form-control:focus { 
            outline: none; 
            border-color: var(--primary); 
            box-shadow: 0 0 0 3px rgba(59,130,246,0.2); 
        }
        
        select.form-control { 
            appearance: none; 
            background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='12' fill='%2394a3b8'%3E%3Cpath d='M6 9L1 4h10z'/%3E%3C/svg%3E"); 
            background-repeat: no-repeat; 
            background-position: right 10px center; 
            padding-right: 30px; 
        }
        
        .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 12px; }
        .flex-row { display: flex; gap: 12px; flex-wrap: wrap; align-items: flex-end; }
        .flex-row .form-group { flex: 1; min-width: 150px; }
        
        .card { 
            background: var(--bg-card); 
            border-radius: 8px; 
            padding: 12px; 
            border: 1px solid var(--border); 
        }
        
        .card-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 10px; }
        .card-title { font-size: 14px; font-weight: 500; }
        
        .badge { padding: 3px 8px; border-radius: 12px; font-size: 11px; font-weight: 500; }
        .badge-success { background: rgba(16,185,129,0.2); color: var(--success); }
        .badge-danger { background: rgba(239,68,68,0.2); color: var(--danger); }
        .badge-warning { background: rgba(245,158,11,0.2); color: var(--warning); }
        
        .modal { 
            display: none; 
            position: fixed; 
            top: 0; 
            left: 0; 
            width: 100%; 
            height: 100%; 
            background: rgba(15, 23, 42, 0.75); 
            backdrop-filter: blur(4px); 
            z-index: 1000; 
            align-items: center; 
            justify-content: center; 
        }
        
        .modal.active { display: flex; }
        
        .modal-content { 
            background: var(--bg-panel); 
            border-radius: 12px; 
            padding: 20px; 
            max-width: 1100px; 
            width: 95%; 
            max-height: 90vh; 
            overflow-y: auto; 
            border: 1px solid var(--border);
            box-shadow: 0 25px 50px -12px rgba(0,0,0,0.5);
        }
        
        .modal-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 16px; padding-bottom: 12px; border-bottom: 1px solid var(--border); }
        .modal-title { font-size: 18px; font-weight: 600; }
        .modal-close { background: none; border: none; color: var(--text-muted); font-size: 24px; cursor: pointer; transition: color 0.2s; }
        .modal-close:hover { color: var(--text-main); }
        
        .poll-layout { display: flex; gap: 16px; min-height: 500px; }
        .poll-left { width: 220px; flex-shrink: 0; background: var(--bg-body); border-radius: 8px; padding: 12px; display: flex; flex-direction: column; }
        .poll-middle { width: 240px; flex-shrink: 0; background: var(--bg-body); border-radius: 8px; padding: 12px; display: none; }
        .poll-middle.active { display: block; }
        .poll-right { flex: 1; background: var(--bg-body); border-radius: 8px; padding: 12px; display: none; }
        .poll-right.active { display: block; }
        
        .panel-title { font-size: 13px; color: var(--text-muted); margin-bottom: 10px; padding-bottom: 6px; border-bottom: 1px solid var(--border); }
        .template-list { flex: 1; overflow-y: auto; }
        
        .template-item { 
            padding: 10px 12px; 
            background: var(--bg-card); 
            border-radius: 6px; 
            margin-bottom: 6px; 
            cursor: pointer; 
            transition: all 0.2s; 
            border: 1px solid transparent;
        }
        .template-item:hover { background: var(--bg-panel); }
        .template-item.active { background: rgba(59,130,246,0.1); border: 1px solid var(--primary); }
        .template-item-name { font-size: 14px; margin-bottom: 4px; }
        .template-item-info { font-size: 11px; color: var(--text-dim); }
        
        .subgroup-list { max-height: 420px; overflow-y: auto; }
        .subgroup-item { 
            padding: 10px 12px; 
            background: var(--bg-card); 
            border-radius: 6px; 
            margin-bottom: 6px; 
            cursor: pointer; 
            transition: all 0.2s; 
            border: 1px solid transparent;
        }
        .subgroup-item:hover { background: var(--bg-panel); }
        .subgroup-item.active { background: rgba(16,185,129,0.1); border: 1px solid var(--success); }
        .subgroup-item-name { font-size: 13px; margin-bottom: 4px; }
        .subgroup-item-sites { font-size: 11px; color: var(--text-dim); }
        
        .site-list-container { max-height: 420px; overflow-y: auto; }
        .site-category { margin-bottom: 12px; }
        .site-category-title { font-size: 12px; color: var(--text-muted); margin-bottom: 8px; padding-bottom: 4px; border-bottom: 1px solid var(--border); }
        .site-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(160px, 1fr)); gap: 6px; }
        
        .site-item { 
            padding: 6px 8px; 
            background: var(--bg-card); 
            border-radius: 4px; 
            cursor: pointer; 
            transition: all 0.2s; 
            display: flex; 
            align-items: center; 
            gap: 6px; 
            font-size: 12px; 
            border: 1px solid transparent;
        }
        .site-item:hover { background: var(--bg-panel); }
        .site-item.selected-main { background: rgba(16,185,129,0.15); border: 1px solid var(--success); }
        .site-item.selected-backup { background: rgba(245,158,11,0.15); border: 1px solid var(--warning); }
        
        .site-checkbox { width: 14px; height: 14px; border-radius: 3px; border: 2px solid var(--text-dim); display: flex; align-items: center; justify-content: center; flex-shrink: 0; }
        .site-checkbox.checked-main { background: var(--success); border-color: var(--success); }
        .site-checkbox.checked-backup { background: var(--warning); border-color: var(--warning); }
        .site-checkbox::after { content: '✓'; color: #000; font-size: 9px; font-weight: bold; }
        .site-name { flex: 1; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
        .site-status-dot { width: 5px; height: 5px; border-radius: 50%; flex-shrink: 0; }
        .status-online { background: var(--success); }
        .status-offline { background: var(--text-dim); }
        
        .empty-state { text-align: center; padding: 30px; color: var(--text-dim); font-size: 13px; }
        
        .toast { 
            position: fixed; 
            top: 20px; 
            right: 20px; 
            padding: 12px 20px; 
            background: var(--bg-panel); 
            border-radius: 6px; 
            border-left: 3px solid var(--primary); 
            z-index: 2000; 
            transform: translateX(120%); 
            transition: transform 0.3s; 
            font-size: 13px; 
            box-shadow: 0 10px 25px rgba(0,0,0,0.3);
        }
        .toast.show { transform: translateX(0); }
        .toast.success { border-left-color: var(--success); }
        .toast.error { border-left-color: var(--danger); }
        .toast.warning { border-left-color: var(--warning); }
        
        .input-row { display: flex; gap: 8px; margin-bottom: 10px; }
        .input-row .form-control { flex: 1; }
        
        .tab-nav { display: flex; gap: 6px; margin-bottom: 16px; border-bottom: 1px solid var(--border); padding-bottom: 10px; }
        .tab-item { padding: 8px 16px; background: transparent; border: none; color: var(--text-muted); cursor: pointer; border-radius: 6px; font-size: 13px; transition: all 0.2s; }
        .tab-item:hover { background: var(--bg-card); }
        .tab-item.active { background: rgba(59,130,246,0.15); color: var(--primary); }
        
        .status-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(180px, 1fr)); gap: 10px; }
        .status-card { background: var(--bg-card); border-radius: 6px; padding: 10px; text-align: center; }
        .status-label { font-size: 11px; color: var(--text-muted); margin-bottom: 4px; }
        .status-value { font-size: 16px; font-weight: 600; }
        
        .current-poll { background: rgba(59,130,246,0.1); border: 1px solid rgba(59,130,246,0.3); }
        .btn-group { display: flex; gap: 6px; flex-wrap: wrap; }
        
        .legend { display: flex; gap: 16px; margin-bottom: 10px; font-size: 11px; }
        .legend-item { display: flex; align-items: center; gap: 4px; }
        .legend-dot { width: 10px; height: 10px; border-radius: 2px; }
        .legend-main { background: var(--success); }
        .legend-backup { background: var(--warning); }
        
        .add-btn { 
            display: flex; 
            align-items: center; 
            justify-content: center; 
            gap: 6px; 
            padding: 8px 12px; 
            background: var(--bg-card); 
            border: 1px dashed var(--text-dim); 
            border-radius: 6px; 
            cursor: pointer; 
            transition: all 0.2s; 
            margin-top: 8px; 
            font-size: 12px; 
            color: var(--text-muted); 
        }
        .add-btn:hover { background: var(--bg-panel); border-color: var(--primary); color: var(--text-main); }
        
        .detail-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 10px; }
        .detail-title { font-size: 14px; font-weight: 500; }
        .detail-actions { display: flex; gap: 6px; }
        .action-bar { display: flex; gap: 8px; margin-bottom: 10px; padding-bottom: 10px; border-bottom: 1px solid var(--border); }
        
        .subgroup-preview { margin: 8px 0; max-height: 120px; overflow-y: auto; }
        .subgroup-preview-item { 
            display: flex; 
            justify-content: space-between; 
            align-items: center; 
            padding: 6px 10px; 
            background: var(--bg-card); 
            border-radius: 4px; 
            margin-bottom: 4px; 
            cursor: pointer; 
            transition: all 0.2s; 
            font-size: 12px; 
        }
        .subgroup-preview-item:hover { background: rgba(59,130,246,0.15); }
        .subgroup-preview-name { color: var(--text-main); }
        .subgroup-preview-count { color: var(--text-dim); font-size: 11px; }
        .subgroup-preview-empty { text-align: center; padding: 10px; color: var(--text-dim); font-size: 12px; }
        
        .poll-config-row { display: flex; align-items: center; gap: 8px; margin: 8px 0; padding: 8px; background: var(--bg-body); border-radius: 4px; }
        .poll-config-row label { font-size: 12px; color: var(--text-muted); white-space: nowrap; }
        .poll-config-row .form-control-sm { width: 60px; padding: 4px 8px; font-size: 12px; background: var(--bg-card); border: 1px solid var(--border); color: var(--text-main); border-radius: 4px; }
        .poll-config-hint { font-size: 11px; color: var(--text-dim); }
        
        .interval-config { display: flex; align-items: center; gap: 8px; margin-bottom: 12px; padding: 10px; background: rgba(59,130,246,0.1); border-radius: 6px; }
        .interval-config label { font-size: 12px; color: var(--text-main); white-space: nowrap; }
        .interval-config .form-control-sm { width: 70px; padding: 6px 10px; font-size: 13px; text-align: center; background: var(--bg-body); border: 1px solid var(--border); color: var(--text-main); border-radius: 4px; }
        .interval-config span { font-size: 12px; color: var(--text-muted); }
        
        .preview-grid { display: flex; flex-direction: column; gap: 20px; }
        .preview-section { background: var(--bg-card); border-radius: 8px; padding: 15px; }
        .preview-sites { display: grid; grid-template-columns: repeat(auto-fill, minmax(180px, 1fr)); gap: 12px; }
        .preview-item { background: var(--bg-body); border-radius: 6px; overflow: hidden; border: 1px solid var(--border); }
        
        .preview-img { 
            aspect-ratio: 16 / 9; 
            background: #000; 
            display: flex; 
            align-items: center; 
            justify-content: center; 
        }
        .preview-img img { 
            width: 100%; 
            height: 100%; 
            object-fit: contain; 
        }
        
        .preview-name { padding: 6px 8px; font-size: 11px; color: var(--text-main); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
        .preview-status { padding: 4px 8px; font-size: 10px; background: var(--bg-card); display: flex; align-items: center; gap: 4px; }
        
        .status-dot { 
            width: 8px; 
            height: 8px; 
            border-radius: 50%; 
            display: inline-block; 
            flex-shrink: 0;
        }
        
        @keyframes pulse { 
            0%, 100% { opacity: 1; transform: scale(1); } 
            50% { opacity: 0.5; transform: scale(1.2); } 
        }
        
        @keyframes spin { 
            0% { transform: rotate(0deg); } 
            100% { transform: rotate(360deg); } 
        }
        
        .loading-spinner { 
            width: 20px; 
            height: 20px; 
            border: 2px solid var(--primary); 
            border-top-color: transparent; 
            border-radius: 50%; 
            animation: spin 1s linear infinite; 
        }
        
        .ai-analyzing { 
            display: flex; 
            align-items: center; 
            gap: 6px; 
        }
        
        .ai-analyzing .status-dot { 
            background: var(--primary); 
            animation: pulse 1.5s infinite; 
        }
    </style>
</head>
<body>
    <div class="container">
        <header><h1>SMC 视频轮询监测系统</h1></header>

        <div class="section" id="loginSection">
            <h2>🔐 连接SMC服务器</h2>
            <div class="flex-row">
                <div class="form-group"><label>SMC地址</label><input type="text" class="form-control" id="smcHost" placeholder="例如: 10.0.20.40"></div>
                <div class="form-group"><label>端口</label><input type="number" class="form-control" id="smcPort" placeholder="443"></div>
                <div class="form-group"><label>用户名</label><input type="text" class="form-control" id="smcUser" placeholder="请输入用户名"></div>
                <div class="form-group"><label>密码</label><input type="password" class="form-control" id="smcPass" placeholder="请输入密码"></div>
                <div class="form-group"><label>&nbsp;</label><button class="btn btn-primary" onclick="connectSMC()">连接</button></div>
            </div>
            <details style="margin-top:12px;">
                <summary style="cursor:pointer;color:rgba(255,255,255,0.7);font-size:13px;">🤖 AI画面检测配置（可选）</summary>
                <div style="margin-top:10px;padding:12px;background:rgba(0,0,0,0.2);border-radius:6px;">
                    <div class="flex-row">
                        <div class="form-group"><label>启用AI检测</label><select class="form-control" id="aiEnabled" onchange="toggleAiConfig()"><option value="false">关闭（使用简单检测）</option><option value="true">启用</option></select></div>
                        <div class="form-group"><label>AI提供商</label><select class="form-control" id="aiProvider" onchange="updateAiModels()">
                            <option value="openai">OpenAI (GPT-4 Vision)</option>
                            <option value="azure">Azure OpenAI</option>
                            <option value="ollama">Ollama (本地)</option>
                            <option value="openai_compatible">兼容OpenAI API</option>
                            <option value="custom">自定义API</option>
                        </select></div>
                        <div class="form-group"><label>模型名称</label><input type="text" class="form-control" id="aiModel" list="aiModelList" placeholder="输入或选择模型">
                            <datalist id="aiModelList">
                                <option value="gpt-4o">
                                <option value="gpt-4o-mini">
                                <option value="gpt-4-turbo">
                                <option value="gpt-4-vision-preview">
                                <option value="claude-3-opus">
                                <option value="claude-3-sonnet">
                                <option value="glm-4v">
                                <option value="qwen-vl-max">
                                <option value="llava">
                                <option value="llama3.2-vision">
                            </datalist>
                        </div>
                    </div>
                    <div class="flex-row">
                        <div class="form-group" style="flex:2;"><label>API地址</label><input type="text" class="form-control" id="aiApiUrl" placeholder="例如: https://api.openai.com/v1"></div>
                        <div class="form-group" style="flex:1;"><label>API密钥</label><input type="password" class="form-control" id="aiApiKey" placeholder="sk-..."></div>
                        <div class="form-group"><label>&nbsp;</label><button class="btn btn-secondary" onclick="testAiConnection()">测试连接</button></div>
                    </div>
                    <div id="aiTestResult" style="margin-top:8px;font-size:12px;display:none;"></div>
                </div>
            </details>
        </div>

        <div class="section" id="mainSection" style="display:none;">
            <h2>📋 会议管理</h2>
            <div class="flex-row">
                <div class="form-group"><label>选择会议</label><select class="form-control" id="conferenceSelect" onchange="selectConference()"><option value="">-- 请选择会议 --</option></select></div>
                <div class="form-group"><label>&nbsp;</label><button class="btn btn-primary" onclick="refreshConferences()">刷新会议</button></div>
            </div>
        </div>

        <div class="section" id="pollSection" style="display:none;">
            <h2>🔄 轮询模板管理</h2>
            <button class="btn btn-primary" onclick="showTemplateModal()">+ 管理轮询模板</button>
            <div id="pollGroupsContainer" style="margin-top:16px;"></div>
        </div>

        <div class="section" id="statusSection" style="display:none;">
            <h2>📊 实时状态</h2>
            <div class="tab-nav">
                <button class="tab-item active" data-tab="status">轮询状态</button>
                <button class="tab-item" data-tab="preview">画面预览</button>
            </div>
            <div id="statusContent"></div>
        </div>
    </div>

    <div class="modal" id="templateModal">
        <div class="modal-content">
            <div class="modal-header">
                <span class="modal-title">轮询模板管理</span>
                <button class="modal-close" onclick="closeTemplateModal()">&times;</button>
            </div>
            <div class="poll-layout">
                <div class="poll-left">
                    <div class="panel-title">模板列表</div>
                    <div class="template-list" id="templateList"></div>
                    <div class="add-btn" onclick="createTemplate()">+ 新建模板</div>
                    <div style="margin-top:10px;display:flex;gap:8px;">
                        <button class="btn btn-secondary btn-sm" onclick="exportTemplates()" style="flex:1;">导出Excel</button>
                        <label class="btn btn-secondary btn-sm" style="flex:1;cursor:pointer;text-align:center;">
                            导入Excel
                            <input type="file" id="importFile" accept=".xlsx,.xls" style="display:none;" onchange="importTemplates(this)">
                        </label>
                    </div>
                </div>
                <div class="poll-middle" id="subgroupPanel">
                    <div class="panel-title">小分组列表</div>
                    <div class="action-bar">
                        <input type="text" class="form-control" id="newSubgroupName" placeholder="小分组名称" style="flex:1">
                        <button class="btn btn-primary btn-sm" onclick="createSubgroup()">添加</button>
                    </div>
                    <div class="subgroup-list" id="subgroupList"></div>
                </div>
                <div class="poll-right" id="sitePanel">
                    <div class="detail-header">
                        <div class="detail-title" id="currentSubgroupName">选择小分组</div>
                        <div class="detail-actions">
                            <button class="btn btn-success btn-sm" onclick="saveAll()">保存全部</button>
                        </div>
                    </div>
                    <div class="legend">
                        <div class="legend-item"><div class="legend-dot legend-main"></div><span>主会场</span></div>
                        <div class="legend-item"><div class="legend-dot legend-backup"></div><span>备用会场</span></div>
                    </div>
                    <div class="site-list-container" id="siteListContainer"></div>
                </div>
            </div>
        </div>
    </div>

    <div class="modal" id="watcherModal">
        <div class="modal-content" style="max-width:600px;">
            <div class="modal-header">
                <span class="modal-title">配置观看会场</span>
                <button class="modal-close" onclick="closeWatcherModal()">&times;</button>
            </div>
            <input type="hidden" id="editWatcherTemplateId">
            <div class="site-list-container" id="watcherSiteList" style="max-height:400px;"></div>
            <button class="btn btn-primary" style="margin-top:12px;" onclick="saveWatchers()">保存</button>
        </div>
    </div>

    <div class="toast" id="toast"></div>

    <script>
        const escapeHTML = str => String(str || '').replace(/[&<>'"]/g, tag => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', "'": '&#39;', '"': '&quot;'}[tag] || tag));
        
        let currentConferenceId = null;
        let sites = [];
        let templates = [];
        let currentTab = 'status';
        let refreshTimer = null;
        let editingTemplateId = null;
        let editingSubgroupId = null;
        let tempTemplates = {};
        
        window.onload = function() {
            loadAiConfig();
        };
        
        function loadAiConfig() {
            fetch('/api/ai/config')
                .then(r => r.json())
                .then(data => {
                    if (data.success && data.config) {
                        const enabledSelect = document.getElementById('aiEnabled');
                        const providerSelect = document.getElementById('aiProvider');
                        const modelInput = document.getElementById('aiModel');
                        const apiUrlInput = document.getElementById('aiApiUrl');
                        const apiKeyInput = document.getElementById('aiApiKey');
                        
                        if (enabledSelect && data.config.enabled !== undefined) {
                            enabledSelect.value = data.config.enabled ? 'true' : 'false';
                        }
                        if (providerSelect && data.config.provider) {
                            providerSelect.value = data.config.provider;
                        }
                        if (modelInput && data.config.model) {
                            modelInput.value = data.config.model;
                        }
                        if (apiUrlInput && data.config.apiUrl) {
                            apiUrlInput.value = data.config.apiUrl;
                        }
                        if (apiKeyInput && data.config.apiKey) {
                            apiKeyInput.value = data.config.apiKey;
                        }
                    }
                })
                .catch(err => console.error('Load AI config error:', err));
        }

        function connectSMC() {
            const host = document.getElementById('smcHost').value;
            const port = document.getElementById('smcPort').value;
            const user = document.getElementById('smcUser').value;
            const pass = document.getElementById('smcPass').value;
            const aiEnabled = document.getElementById('aiEnabled').value === 'true';
            const aiProvider = document.getElementById('aiProvider').value;
            const aiModel = document.getElementById('aiModel').value;
            const aiApiUrl = document.getElementById('aiApiUrl').value;
            const aiApiKey = document.getElementById('aiApiKey').value;
            fetch('/api/connect', { method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({host, port, user, pass, aiEnabled, aiProvider, aiModel, aiApiUrl, aiApiKey}) })
            .then(r => r.json()).then(data => {
                if (data.success) {
                    showToast('连接成功', 'success');
                    document.getElementById('loginSection').style.display = 'none';
                    document.getElementById('mainSection').style.display = 'block';
                    refreshConferences();
                } else {
                    showToast('连接失败: ' + data.error, 'error');
                }
            });
        }

        function refreshConferences() {
            fetch('/api/conferences').then(r => r.json()).then(data => {
                const select = document.getElementById('conferenceSelect');
                select.innerHTML = '<option value="">-- 请选择会议 --</option>';
                const confList = data.conferences || data;
                confList.forEach(conf => {
                    const name = conf.name || conf.subject || conf.uri || conf.id;
                    const id = conf.id || conf.conferenceId;
                    select.innerHTML += `<option value="${id}">${escapeHTML(name)}</option>`;
                });
            });
        }

        function selectConference() {
            const confId = document.getElementById('conferenceSelect').value;
            if (!confId) return;
            currentConferenceId = confId;
            fetch('/api/conference/select', { method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({conference_id: confId}) })
            .then(r => r.json()).then(data => {
                if (data.success) {
                    sites = data.sites;
                    showToast('会议加载成功，共 ' + sites.length + ' 个会场', 'success');
                    document.getElementById('pollSection').style.display = 'block';
                    document.getElementById('statusSection').style.display = 'block';
                    loadTemplates();
                    startAutoRefresh();
                }
            });
        }

        function startAutoRefresh() {
            if (refreshTimer) clearInterval(refreshTimer);
            refreshTimer = setInterval(loadTemplates, 3000);
        }

        function loadTemplates() {
            fetch('/api/templates').then(r => r.json()).then(data => {
                templates = data;
                renderTemplates();
                if (currentTab === 'status') renderStatus();
            });
        }

        function renderTemplates() {
            const container = document.getElementById('pollGroupsContainer');
            if (!templates.length) {
                container.innerHTML = '<div class="empty-state">暂无轮询模板，请点击"管理轮询模板"创建</div>';
                return;
            }
            
            container.innerHTML = '<div class="grid">' + templates.map(t => {
                const totalSites = t.subgroups ? t.subgroups.reduce((sum, sg) => sum + sg.main_sites.length, 0) : 0;
                const defaultPicNum = Math.min(totalSites, 4);
                const watchingCount = t.watching_sites ? t.watching_sites.length : 0;
                
                return `
                <div class="card ${t.status === 'running' ? 'current-poll' : ''}">
                    <div class="card-header">
                        <span class="card-title">${escapeHTML(t.name)}</span>
                        <span class="badge badge-${t.status === 'running' ? 'success' : 'warning'}">${t.status === 'running' ? '运行中' : '已停止'}</span>
                    </div>
                    <div class="subgroup-preview">
                        ${t.subgroups && t.subgroups.length ? t.subgroups.map(sg => `
                            <div class="subgroup-preview-item" onclick="quickEditSubgroup('${t.id}', '${sg.id}')">
                                <span class="subgroup-preview-name">${escapeHTML(sg.name)}</span>
                                <span class="subgroup-preview-count">${sg.main_sites.length}主/${sg.backup_sites.length}备</span>
                            </div>
                        `).join('') : '<div class="subgroup-preview-empty">暂无小分组</div>'}
                    </div>
                    <div class="poll-config-row">
                        <label>画面数:</label>
                        <input type="number" id="picNum_${t.id}" value="${defaultPicNum}" min="1" max="16" class="form-control form-control-sm" ${t.status === 'running' ? 'disabled' : ''}>
                        <span class="poll-config-hint">轮询${totalSites}个 / 观看${watchingCount}个</span>
                    </div>
                    <div class="btn-group">
                        ${t.status !== 'running' ? `<button class="btn btn-success btn-sm" onclick="startTemplate('${t.id}')">启动</button>` : `<button class="btn btn-danger btn-sm" onclick="stopTemplate('${t.id}')">停止</button>`}
                        <button class="btn btn-primary btn-sm" onclick="editWatchers('${t.id}')">观看配置${watchingCount > 0 ? '('+watchingCount+')' : ''}</button>
                        <button class="btn btn-danger btn-sm" onclick="deleteTemplate('${t.id}')">删除</button>
                    </div>
                </div>`;
            }).join('') + '</div>';
        }
        
        function quickEditTemplate(templateId) {
            showTemplateModal();
            selectTemplate(templateId);
        }
        
        function quickEditSubgroup(templateId, subgroupId) {
            showTemplateModal();
            selectTemplate(templateId);
            setTimeout(() => selectSubgroup(subgroupId), 100);
        }

        function showTemplateModal() {
            tempTemplates = {};
            templates.forEach(t => {
                tempTemplates[t.id] = {
                    name: t.name,
                    subgroups: t.subgroups ? t.subgroups.map(sg => ({
                        id: sg.id,
                        name: sg.name,
                        main_sites: [...sg.main_sites],
                        backup_sites: [...sg.backup_sites]
                    })) : []
                };
            });
            editingTemplateId = null;
            editingSubgroupId = null;
            renderTemplateList();
            document.getElementById('subgroupPanel').classList.remove('active');
            document.getElementById('sitePanel').classList.remove('active');
            document.getElementById('templateModal').classList.add('active');
        }

        function closeTemplateModal() { document.getElementById('templateModal').classList.remove('active'); }

        function renderTemplateList() {
            const container = document.getElementById('templateList');
            const list = Object.entries(tempTemplates);
            if (!list.length) {
                container.innerHTML = '<div class="empty-state">暂无模板</div>';
                return;
            }
            container.innerHTML = list.map(([id, t]) => `
                <div class="template-item ${editingTemplateId === id ? 'active' : ''}" onclick="selectTemplate('${id}')">
                    <div class="template-item-name">${escapeHTML(t.name)}</div>
                    <div class="template-item-info">${t.subgroups.length}个小分组</div>
                </div>
            `).join('');
        }

        function renderSubgroupList() {
            const container = document.getElementById('subgroupList');
            if (!editingTemplateId) {
                container.innerHTML = '<div class="empty-state">请先选择模板</div>';
                return;
            }
            const template = tempTemplates[editingTemplateId];
            if (!template || !template.subgroups.length) {
                container.innerHTML = '<div class="empty-state">暂无小分组</div>';
                return;
            }
            container.innerHTML = template.subgroups.map(sg => `
                <div class="subgroup-item ${editingSubgroupId === sg.id ? 'active' : ''}" onclick="selectSubgroup('${sg.id}')">
                    <div class="subgroup-item-name">${escapeHTML(sg.name)}</div>
                    <div class="subgroup-item-sites">主${sg.main_sites.length}/备${sg.backup_sites.length} | ${sg.interval || 10}秒</div>
                </div>
            `).join('');
        }

        function renderSiteList() {
            const container = document.getElementById('siteListContainer');
            if (!editingSubgroupId) {
                container.innerHTML = '<div class="empty-state">请选择小分组</div>';
                return;
            }
            
            const template = tempTemplates[editingTemplateId];
            if (!template) return;
            const subgroup = template.subgroups.find(sg => sg.id === editingSubgroupId);
            if (!subgroup) return;
            
            document.getElementById('currentSubgroupName').textContent = subgroup.name;
            
            const onlineSites = sites.filter(s => s.status === 'online');
            const offlineSites = sites.filter(s => s.status !== 'online');
            
            let html = `
                <div class="interval-config">
                    <label>停留时长:</label>
                    <input type="number" id="subgroupInterval" value="${subgroup.interval || 10}" min="3" max="300" class="form-control form-control-sm" onchange="updateSubgroupInterval(this.value)">
                    <span>秒</span>
                </div>
            `;
            
            if (onlineSites.length) {
                html += `<div class="site-category">
                    <div class="site-category-title">在线会场 (${onlineSites.length})</div>
                    <div class="site-grid">
                        ${onlineSites.map(s => {
                            let selClass = '';
                            if (subgroup.main_sites.includes(s.id)) selClass = 'selected-main';
                            else if (subgroup.backup_sites.includes(s.id)) selClass = 'selected-backup';
                            return `<div class="site-item ${selClass}" onclick="toggleSite('${s.id}')">
                                <div class="site-checkbox ${selClass ? 'checked-' + (selClass === 'selected-main' ? 'main' : 'backup') : ''}"></div>
                                <div class="site-name">${escapeHTML(s.name)}</div>
                                <div class="site-status-dot status-online"></div>
                            </div>`;
                        }).join('')}
                    </div>
                </div>`;
            }
            
            if (offlineSites.length) {
                html += `<div class="site-category">
                    <div class="site-category-title">离线会场 (${offlineSites.length})</div>
                    <div class="site-grid">
                        ${offlineSites.map(s => {
                            let selClass = '';
                            if (subgroup.main_sites.includes(s.id)) selClass = 'selected-main';
                            else if (subgroup.backup_sites.includes(s.id)) selClass = 'selected-backup';
                            return `<div class="site-item ${selClass}" onclick="toggleSite('${s.id}')">
                                <div class="site-checkbox ${selClass ? 'checked-' + (selClass === 'selected-main' ? 'main' : 'backup') : ''}"></div>
                                <div class="site-name">${escapeHTML(s.name)}</div>
                                <div class="site-status-dot status-offline"></div>
                            </div>`;
                        }).join('')}
                    </div>
                </div>`;
            }
            
            container.innerHTML = html;
        }
        
        function updateSubgroupInterval(value) {
            if (!editingSubgroupId || !editingTemplateId) return;
            const template = tempTemplates[editingTemplateId];
            if (!template) return;
            const subgroup = template.subgroups.find(sg => sg.id === editingSubgroupId);
            if (subgroup) {
                subgroup.interval = parseInt(value) || 10;
                renderSubgroupList();
            }
        }

        function createTemplate() {
            const name = '模板 ' + (Object.keys(tempTemplates).length + 1);
            const id = 'new_' + Date.now();
            tempTemplates[id] = { name, subgroups: [] };
            editingTemplateId = id;
            editingSubgroupId = null;
            renderTemplateList();
            document.getElementById('subgroupPanel').classList.add('active');
            renderSubgroupList();
            document.getElementById('sitePanel').classList.remove('active');
        }

        function selectTemplate(id) {
            editingTemplateId = id;
            editingSubgroupId = null;
            renderTemplateList();
            document.getElementById('subgroupPanel').classList.add('active');
            renderSubgroupList();
            document.getElementById('sitePanel').classList.remove('active');
        }

        function createSubgroup() {
            if (!editingTemplateId) { showToast('请先选择模板', 'error'); return; }
            const name = document.getElementById('newSubgroupName').value.trim();
            if (!name) { showToast('请输入小分组名称', 'error'); return; }
            
            const template = tempTemplates[editingTemplateId];
            const id = 'sg_' + Date.now();
            template.subgroups.push({ id, name, main_sites: [], backup_sites: [], interval: 10 });
            document.getElementById('newSubgroupName').value = '';
            renderSubgroupList();
            selectSubgroup(id);
        }

        function selectSubgroup(id) {
            editingSubgroupId = id;
            renderSubgroupList();
            document.getElementById('sitePanel').classList.add('active');
            renderSiteList();
        }

        function toggleSite(siteId) {
            if (!editingSubgroupId) return;
            const template = tempTemplates[editingTemplateId];
            if (!template) return;
            const subgroup = template.subgroups.find(sg => sg.id === editingSubgroupId);
            if (!subgroup) return;
            
            const mainIdx = subgroup.main_sites.indexOf(siteId);
            const backupIdx = subgroup.backup_sites.indexOf(siteId);
            
            if (mainIdx >= 0) {
                subgroup.main_sites.splice(mainIdx, 1);
                subgroup.backup_sites.push(siteId);
            } else if (backupIdx >= 0) {
                subgroup.backup_sites.splice(backupIdx, 1);
            } else {
                subgroup.main_sites.push(siteId);
            }
            renderSiteList();
            renderSubgroupList();
        }

        function saveAll() {
            if (!editingTemplateId) { showToast('请先选择模板', 'error'); return; }
            const template = tempTemplates[editingTemplateId];
            if (!template) return;
            
            if (editingTemplateId.startsWith('new_')) {
                fetch('/api/templates/add', { method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({ name: template.name, subgroups: template.subgroups }) })
                .then(r => r.json()).then(data => {
                    if (data.success) { showToast('保存成功', 'success'); closeTemplateModal(); loadTemplates(); }
                });
            } else {
                fetch('/api/templates/update', { method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({ template_id: editingTemplateId, name: template.name, subgroups: template.subgroups }) })
                .then(r => r.json()).then(data => {
                    if (data.success) { showToast('更新成功', 'success'); closeTemplateModal(); loadTemplates(); }
                });
            }
        }

        function startTemplate(templateId) {
            const template = templates.find(t => t.id === templateId);
            
            if (!template.watching_sites || template.watching_sites.length === 0) {
                showToast('请先配置观看会场', 'error');
                return;
            }
            
            const picNumInput = document.getElementById('picNum_' + templateId);
            const picNum = picNumInput ? parseInt(picNumInput.value) || 4 : 4;
            
            fetch('/api/templates/start', { method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({template_id: templateId, pic_num: picNum}) })
            .then(r => r.json()).then(data => { 
                if (data.success) { 
                    showToast('启动成功', 'success'); 
                    loadTemplates();
                    startAutoMonitor();
                } 
            });
        }
        
        let autoMonitorTimerId = null;
        window.monitorRunning = false;
        
        function startAutoMonitor() {
            if (window.monitorRunning) return;
            window.monitorRunning = true;
            
            if (!window.previewQueue) {
                window.previewQueue = [];
                window.currentPreviewIndex = 0;
            }
            
            loopMonitor();
        }
        
        function stopAutoMonitor() {
            window.monitorRunning = false;
            if (autoMonitorTimerId) {
                clearTimeout(autoMonitorTimerId);
                autoMonitorTimerId = null;
            }
        }
        
        function loopMonitor() {
            if (!window.monitorRunning) return;
            
            const runningTemplates = templates.filter(t => t.status === 'running');
            if (runningTemplates.length === 0) {
                stopAutoMonitor();
                return;
            }
            
            const allSites = [];
            runningTemplates.forEach(t => {
                (t.subgroups || []).forEach(sg => {
                    allSites.push(...(sg.main_sites || []), ...(sg.backup_sites || []));
                });
            });
            
            const uniqueSites = [...new Set(allSites)];
            
            uniqueSites.forEach(siteId => {
                if (!window.previewQueue.includes(siteId)) {
                    window.previewQueue.push(siteId);
                }
            });
            
            if (!window.previewQueue || window.previewQueue.length === 0) {
                autoMonitorTimerId = setTimeout(loopMonitor, 5000);
                return;
            }
            
            if (window.currentPreviewIndex >= window.previewQueue.length) {
                window.currentPreviewIndex = 0;
            }
            
            const siteId = window.previewQueue[window.currentPreviewIndex];
            window.currentPreviewIndex = (window.currentPreviewIndex + 1) % window.previewQueue.length;
            
            fetch(`/api/preview/${siteId}`)
                .then(r => r.json())
                .then(data => {
                    if (data.success) {
                        return checkImageQualityAuto(siteId);
                    }
                })
                .catch(err => {
                    console.error('Auto monitor error:', err);
                })
                .finally(() => {
                    if (window.monitorRunning) {
                        autoMonitorTimerId = setTimeout(loopMonitor, 5000);
                    }
                });
        }
        
        function checkImageQualityAuto(siteId) {
            return fetch('/api/monitor/check', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({site_id: siteId})
            })
            .then(r => r.json())
            .then(data => {
                if (data.success && data.quality === 'error') {
                    console.log(`Site ${siteId} error detected: ${data.reason}`);
                    if (data.auto_switched) {
                        showToast(`检测到异常，已自动切换到备用会场`, 'warning');
                        loadTemplates();
                    }
                    if (data.cooldown) {
                        console.log(`Site ${siteId} is in cooldown period`);
                    }
                }
            })
            .catch(err => console.error('Quality check error:', err));
        }

        function stopTemplate(templateId) {
            fetch('/api/templates/stop', { method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({template_id: templateId}) })
            .then(r => r.json()).then(data => { if (data.success) { showToast('已停止', 'success'); loadTemplates(); } });
        }

        function deleteTemplate(templateId) {
            if (!confirm('确定删除此模板?')) return;
            fetch('/api/templates/delete', { method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({template_id: templateId}) })
            .then(r => r.json()).then(data => { if (data.success) { showToast('已删除', 'success'); loadTemplates(); } });
        }
        
        function exportTemplates() {
            window.location.href = '/api/templates/export';
        }
        
        function importTemplates(input) {
            if (!input.files || !input.files[0]) return;
            
            const formData = new FormData();
            formData.append('file', input.files[0]);
            
            showToast('正在导入并匹配会场名称...', 'info');
            
            fetch('/api/templates/import', { method: 'POST', body: formData })
            .then(r => r.json())
            .then(data => {
                if (data.success) {
                    let msg = `导入成功: ${data.groups}个分组`;
                    if (data.matched_by_local > 0) {
                        msg += `，本地匹配${data.matched_by_local}个`;
                    }
                    if (data.matched_by_ai > 0) {
                        msg += `，AI匹配${data.matched_by_ai}个`;
                    }
                    if (data.unmatched && data.unmatched.length > 0) {
                        msg += `\n未匹配: ${data.unmatched.join(', ')}`;
                    }
                    showToast(msg, 'success');
                    loadTemplates();
                } else {
                    showToast('导入失败: ' + data.error, 'error');
                }
                input.value = '';
            })
            .catch(err => {
                showToast('导入失败: ' + err, 'error');
                input.value = '';
            });
        }

        function editWatchers(templateId) {
            document.getElementById('editWatcherTemplateId').value = templateId;
            const template = templates.find(t => t.id === templateId);
            const container = document.getElementById('watcherSiteList');
            container.innerHTML = `<div class="site-grid">
                ${sites.map(s => {
                    const selected = template && template.watching_sites && template.watching_sites.includes(s.id);
                    return `<div class="site-item ${selected ? 'selected-main' : ''}" onclick="toggleWatcher(this)">
                        <div class="site-checkbox ${selected ? 'checked-main' : ''}"></div>
                        <div class="site-name">${escapeHTML(s.name)}</div>
                    </div>`;
                }).join('')}
            </div>`;
            document.getElementById('watcherModal').classList.add('active');
        }

        function toggleWatcher(el) {
            el.classList.toggle('selected-main');
            el.querySelector('.site-checkbox').classList.toggle('checked-main');
        }

        function closeWatcherModal() { document.getElementById('watcherModal').classList.remove('active'); }

        function saveWatchers() {
            const templateId = document.getElementById('editWatcherTemplateId').value;
            const selected = document.querySelectorAll('#watcherSiteList .site-item.selected-main');
            const watchers = Array.from(selected).map(el => el.querySelector('.site-name').textContent);
            const siteIds = sites.filter(s => watchers.includes(s.name)).map(s => s.id);
            fetch('/api/templates/watchers', { method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({template_id: templateId, watchers: siteIds}) })
            .then(r => r.json()).then(data => { if (data.success) { showToast('保存成功', 'success'); closeWatcherModal(); loadTemplates(); } });
        }

        document.querySelectorAll('.tab-item').forEach(item => {
            item.addEventListener('click', function() {
                document.querySelectorAll('.tab-item').forEach(t => t.classList.remove('active'));
                this.classList.add('active');
                currentTab = this.dataset.tab;
                renderStatus();
            });
        });

        function renderStatus() {
            const content = document.getElementById('statusContent');
            if (currentTab === 'status') {
                if (!templates.length) { content.innerHTML = '<div class="empty-state">暂无运行中的轮询</div>'; return; }
                content.innerHTML = templates.map(t => {
                    const watchingCount = t.watching_sites ? t.watching_sites.length : 0;
                    return `
                    <div class="card" style="margin-bottom:12px;">
                        <div class="card-header">
                            <span class="card-title">${escapeHTML(t.name)}</span>
                            <span class="badge badge-${t.status === 'running' ? 'success' : 'warning'}">${t.status === 'running' ? '运行中' : '已停止'}</span>
                        </div>
                        <div style="font-size:13px;margin-bottom:10px;">
                            观看会场: <strong style="color:#00d4ff;">${watchingCount}个</strong>
                        </div>
                        ${(t.subgroups || []).map(sg => {
                            const mainSiteNames = (sg.main_sites || []).map(id => {
                                const site = sites.find(s => s.id === id);
                                return site ? site.name : id;
                            });
                            const backupSiteNames = (sg.backup_sites || []).map(id => {
                                const site = sites.find(s => s.id === id);
                                return site ? site.name : id;
                            });
                            return `
                            <div style="margin-bottom:12px;padding:10px;background:rgba(0,0,0,0.2);border-radius:6px;">
                                <div style="font-size:12px;color:#00d4ff;margin-bottom:6px;">📁 ${escapeHTML(sg.name)} (${sg.interval || 10}秒)</div>
                                ${mainSiteNames.length ? `<div style="font-size:11px;color:rgba(255,255,255,0.8);margin-bottom:4px;">
                                    <span style="color:#00ff88;">主会场:</span> ${mainSiteNames.map(n => escapeHTML(n)).join('、')}
                                </div>` : ''}
                                ${backupSiteNames.length ? `<div style="font-size:11px;color:rgba(255,255,255,0.6);">
                                    <span style="color:#ffa502;">备用:</span> ${backupSiteNames.map(n => escapeHTML(n)).join('、')}
                                </div>` : ''}
                            </div>`;
                        }).join('')}
                    </div>`;
                }).join('');
            } else {
                renderPreview();
            }
        }
        
        function renderPreview() {
            const content = document.getElementById('statusContent');
            const runningTemplates = templates.filter(t => t.status === 'running');
            
            if (!runningTemplates.length) {
                content.innerHTML = '<div class="empty-state">暂无运行中的轮询模板</div>';
                return;
            }
            
            let html = '<div class="preview-grid">';
            
            window.previewQueue = [];
            window.currentPreviewIndex = 0;
            window.aiCheckQueue = [];
            window.currentAiCheckIndex = 0;
            
            runningTemplates.forEach(t => {
                const allSites = [];
                (t.subgroups || []).forEach(sg => {
                    allSites.push(...(sg.main_sites || []), ...(sg.backup_sites || []));
                });
                
                html += `<div class="preview-section">
                    <h3 style="margin:0 0 10px 0;color:var(--primary);">${escapeHTML(t.name)}</h3>
                    <div class="preview-sites">`;
                
                allSites.forEach(siteId => {
                    const site = sites.find(s => s.id === siteId);
                    const siteName = site ? site.name : siteId;
                    html += `<div class="preview-item" id="preview_${siteId}">
                        <div class="preview-img" id="img_${siteId}">
                            <div class="loading-spinner"></div>
                        </div>
                        <div class="preview-name">${escapeHTML(siteName)}</div>
                        <div class="preview-status" id="status_${siteId}">
                            <span class="status-dot" style="background:var(--text-dim);"></span>
                            <span style="color:var(--text-muted);">等待检测</span>
                        </div>
                    </div>`;
                    if (!window.previewQueue.includes(siteId)) {
                        window.previewQueue.push(siteId);
                    }
                });
                
                html += `</div></div>`;
            });
            
            html += '</div>';
            content.innerHTML = html;
            
            processPreviewQueue();
        }
        
        function processPreviewQueue() {
            if (!window.previewQueue || window.previewQueue.length === 0) return;
            
            if (window.currentPreviewIndex >= window.previewQueue.length) {
                window.currentPreviewIndex = 0;
            }
            
            const siteId = window.previewQueue[window.currentPreviewIndex];
            loadPreview(siteId);
            
            window.currentPreviewIndex++;
            
            setTimeout(processPreviewQueue, 10000);
        }
        
        function loadPreview(siteId) {
            const imgDiv = document.getElementById(`img_${siteId}`);
            if (imgDiv) {
                imgDiv.innerHTML = '<div class="loading-spinner"></div>';
            }
            
            fetch(`/api/preview/${siteId}`)
                .then(r => r.json())
                .then(data => {
                    if (data.success) {
                        if (imgDiv) {
                            imgDiv.innerHTML = `<img src="data:image/jpeg;base64,${data.data}">`;
                        }
                        addToAiCheckQueue(siteId);
                    } else {
                        if (imgDiv) {
                            imgDiv.innerHTML = '<span style="color:var(--danger);font-size:10px;">加载失败</span>';
                        }
                    }
                })
                .catch(err => {
                    console.error('Preview load error:', err);
                    if (imgDiv) {
                        imgDiv.innerHTML = '<span style="color:var(--danger);font-size:10px;">加载错误</span>';
                    }
                });
        }
        
        function addToAiCheckQueue(siteId) {
            if (!window.aiCheckQueue) window.aiCheckQueue = [];
            if (!window.aiCheckQueue.includes(siteId)) {
                window.aiCheckQueue.push(siteId);
                if (window.aiCheckQueue.length === 1) {
                    processAiCheckQueue();
                }
            }
        }
        
        function processAiCheckQueue() {
            if (!window.aiCheckQueue || window.aiCheckQueue.length === 0) {
                setTimeout(processAiCheckQueue, 5000);
                return;
            }
            
            const siteId = window.aiCheckQueue.shift();
            checkImageQuality(siteId);
        }
        
        function checkImageQuality(siteId) {
            const statusDiv = document.getElementById(`status_${siteId}`);
            if (statusDiv) {
                statusDiv.innerHTML = `<div class="ai-analyzing"><span class="status-dot"></span><span>AI 分析中...</span></div>`;
            }
            
            fetch('/api/monitor/check', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({site_id: siteId})
            })
            .then(r => r.json())
            .then(data => {
                if (statusDiv && data.success) {
                    const quality = data.quality;
                    const reason = data.reason;
                    let dotColor = 'var(--success)';
                    let textColor = 'var(--success)';
                    let text = '正常';
                    
                    if (quality === 'error') {
                        dotColor = 'var(--danger)';
                        textColor = 'var(--danger)';
                        text = '异常: ' + (reason || '未知');
                        if (data.auto_switched) {
                            text += ' (已切换)';
                        }
                    } else if (quality === 'warning') {
                        dotColor = 'var(--warning)';
                        textColor = 'var(--warning)';
                        text = '警告: ' + (reason || '未知');
                    }
                    
                    statusDiv.innerHTML = `<span class="status-dot" style="background:${dotColor};"></span><span style="color:${textColor};">${text}</span>`;
                    
                    if (data.auto_switched) {
                        showToast(`检测到异常，已自动切换到备用会场`, 'warning');
                    }
                }
                
                const delay = data.decode_speed ? Math.max(1000, data.decode_speed * 100) : 3000;
                setTimeout(processAiCheckQueue, delay);
            })
            .catch(err => {
                console.error('Quality check error:', err);
                if (statusDiv) {
                    statusDiv.innerHTML = `<span class="status-dot" style="background:var(--danger);"></span><span style="color:var(--danger);">检测失败</span>`;
                }
                setTimeout(processAiCheckQueue, 3000);
            });
        }

        function showToast(msg, type = 'info') {
            const toast = document.getElementById('toast');
            toast.textContent = msg;
            toast.className = 'toast ' + type + ' show';
            setTimeout(() => toast.classList.remove('show'), 3000);
        }
        
        function toggleAiConfig() {
            const enabled = document.getElementById('aiEnabled').value === 'true';
        }
        
        function updateAiModels() {
            const provider = document.getElementById('aiProvider').value;
            const modelInput = document.getElementById('aiModel');
            const apiUrlInput = document.getElementById('aiApiUrl');
            
            const suggestions = {
                'openai': ['gpt-4o', 'gpt-4o-mini', 'gpt-4-turbo', 'gpt-4-vision-preview'],
                'azure': ['gpt-4o', 'gpt-4-turbo'],
                'ollama': ['llava', 'llama3.2-vision', 'bakllava', 'moondream'],
                'openai_compatible': ['gpt-4o', 'claude-3-opus', 'claude-3-sonnet', 'glm-4v', 'qwen-vl-max', 'yi-vision'],
                'custom': []
            };
            
            const datalist = document.getElementById('aiModelList');
            datalist.innerHTML = suggestions[provider].map(m => `<option value="${m}">`).join('');
            
            if (suggestions[provider].length > 0) {
                modelInput.value = suggestions[provider][0];
            }
            
            if (provider === 'openai') {
                apiUrlInput.placeholder = 'https://api.openai.com/v1';
            } else if (provider === 'azure') {
                apiUrlInput.placeholder = 'https://your-resource.openai.azure.com';
            } else if (provider === 'ollama') {
                apiUrlInput.placeholder = 'http://localhost:11434';
            } else if (provider === 'openai_compatible') {
                apiUrlInput.placeholder = '如: https://open.bigmodel.cn/api/paas/v4';
            } else {
                apiUrlInput.placeholder = 'API基础地址(不含/chat/completions)';
            }
        }
        
        function testAiConnection() {
            const provider = document.getElementById('aiProvider').value;
            const model = document.getElementById('aiModel').value;
            const apiUrl = document.getElementById('aiApiUrl').value;
            const apiKey = document.getElementById('aiApiKey').value;
            
            const resultDiv = document.getElementById('aiTestResult');
            resultDiv.style.display = 'block';
            resultDiv.innerHTML = '<span style="color:#ffa502">正在测试连接，发送测试图片...</span>';
            
            fetch('/api/ai/test', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({provider, model, apiUrl, apiKey})
            })
            .then(r => r.json())
            .then(data => {
                if (data.success) {
                    let html = `<span style="color:#00ff88">✓ ${data.message}</span>`;
                    if (data.response) {
                        html += `<br><span style="color:rgba(255,255,255,0.7);font-size:11px;">AI响应: ${data.response}</span>`;
                    }
                    resultDiv.innerHTML = html;
                } else {
                    resultDiv.innerHTML = `<span style="color:#ff4757">✗ ${data.error}</span>`;
                }
            })
            .catch(err => {
                resultDiv.innerHTML = `<span style="color:#ff4757">✗ 测试失败: ${err}</span>`;
            });
        }
    </script>
</body>
</html>
'''


@app.route('/')
def index():
    return render_template_string(HTML_TEMPLATE)


@app.route('/api/connect', methods=['POST'])
def connect():
    data = request.json
    config.SMC_HOST = data.get('host', config.SMC_HOST)
    config.SMC_PORT = int(data.get('port', config.SMC_PORT))
    config.SMC_USERNAME = data.get('user', config.SMC_USERNAME)
    config.SMC_PASSWORD = data.get('pass', config.SMC_PASSWORD)
    config.AI_API_ENABLED = data.get('aiEnabled', False)
    config.AI_PROVIDER = data.get('aiProvider', 'openai_compatible')
    config.AI_MODEL = data.get('aiModel', 'GLM-4.6V-Flash')
    config.AI_API_URL = data.get('aiApiUrl', 'https://open.bigmodel.cn/api/paas/v4/chat/completions')
    config.AI_API_KEY = data.get('aiApiKey', '')
    config.save_ai_config()
    auth.token = None
    conference_manager.session = None
    import requests
    req_session = requests.Session()
    req_session.verify = False
    if auth.login(req_session):
        conference_manager.session = req_session
        session['is_auth'] = True
        return jsonify({"success": True})
    return jsonify({"success": False, "error": auth.get_last_error()}), 401


@app.route('/api/conferences', methods=['GET'])
@require_auth
def get_conferences():
    if not auth.is_token_valid():
        conference_manager.create_session()
        if not auth.login(conference_manager.session):
            return jsonify({"error": "认证失败"}), 401
    conferences = conference_manager.get_conferences()
    return jsonify({"conferences": conferences, "count": len(conferences)})


@app.route('/api/conference/select', methods=['POST'])
@require_auth
def select_conference():
    data = request.json
    conference_id = data.get('conference_id')
    if not auth.is_token_valid():
        if not conference_manager.session:
            conference_manager.create_session()
        if not auth.login(conference_manager.session):
            return jsonify({"success": False, "error": "认证失败"}), 401
    session['conf_id'] = conference_id
    poll_manager.set_conference(conference_id)
    participants = conference_manager.get_conference_participants(conference_id)
    sites = []
    for p in participants:
        general = p.get('generalParam', {})
        state = p.get('state', {})
        site_id = general.get('id') or p.get('id') or p.get('participantId', '')
        name = general.get('name') or p.get('name') or general.get('uri', '')
        is_online = state.get('online', False) if state else p.get('online', False)
        status = 'online' if is_online else 'offline'
        sites.append({'id': site_id, 'name': name, 'status': status})
    logger.info(f"Selected conference {conference_id}, loaded {len(sites)} sites")
    return jsonify({"success": True, "sites": sites})


@app.route('/api/templates', methods=['GET'])
@require_auth
def get_templates():
    result = []
    for tid, tdata in templates_data.items():
        result.append({
            'id': tid,
            'name': tdata['name'],
            'status': tdata.get('status', 'stopped'),
            'current_site': tdata.get('current_site'),
            'subgroups': tdata.get('subgroups', []),
            'watching_sites': tdata.get('watching_sites', [])
        })
    return jsonify(result)


@app.route('/api/templates/add', methods=['POST'])
@require_auth
def add_template():
    data = request.json
    import uuid
    template_id = str(uuid.uuid4())[:8]
    templates_data[template_id] = {
        'name': data.get('name'),
        'subgroups': data.get('subgroups', []),
        'status': 'stopped',
        'watching_sites': []
    }
    save_templates()
    return jsonify({"success": True, "id": template_id})


@app.route('/api/templates/update', methods=['POST'])
@require_auth
def update_template():
    data = request.json
    template_id = data.get('template_id')
    if template_id in templates_data:
        templates_data[template_id]['name'] = data.get('name')
        templates_data[template_id]['subgroups'] = data.get('subgroups', [])
        save_templates()
        return jsonify({"success": True})
    return jsonify({"success": False, "error": "模板不存在"}), 404


@app.route('/api/templates/start', methods=['POST'])
@require_auth
def start_template():
    data = request.json
    template_id = data.get('template_id')
    if template_id in templates_data:
        template = templates_data[template_id]
        template['status'] = 'running'
        
        subgroups = template.get('subgroups', [])
        for sg in subgroups:
            for site in sg.get('main_sites', []) + sg.get('backup_sites', []):
                poll_manager.add_site_to_group(template_id + '_' + sg['id'], site)
        
        watching_sites = template.get('watching_sites', [])
        conf_id = session.get('conf_id')
        
        if conf_id and subgroups and watching_sites:
            subPicPollInfoList = []
            
            pic_num = len(subgroups) if subgroups else 1
            
            for sg in subgroups:
                main_sites = sg.get('main_sites', [])
                backup_sites = sg.get('backup_sites', [])
                all_sites = main_sites + backup_sites
                
                if all_sites:
                    participantIds = []
                    for site_id in all_sites:
                        participantIds.append({
                            "participantId": site_id,
                            "streamNumber": 0
                        })
                    
                    while len(participantIds) < pic_num:
                        participantIds.append({
                            "participantId": all_sites[0],
                            "streamNumber": 0
                        })
                    
                    subPicPollInfoList.append({
                        "interval": sg.get('interval', 10),
                        "participantIds": participantIds
                    })
            
            if subPicPollInfoList:
                multi_pic_poll_dto = {
                    "picNum": pic_num,
                    "mode": 1,
                    "pollStatus": "SET_AND_START",
                    "subPicPollInfoList": subPicPollInfoList
                }
                
                set_count = 0
                for watcher_id in watching_sites:
                    result = conference_manager.set_participant_multi_pic_poll(conf_id, watcher_id, multi_pic_poll_dto)
                    if result:
                        set_count += 1
                
                logger.info(f"Template {template_id} started: {pic_num} pictures, {len(subPicPollInfoList)} rounds, {set_count}/{len(watching_sites)} watchers")
            else:
                logger.error(f"No valid sub-pictures for template {template_id}")
        else:
            if not watching_sites:
                logger.warning(f"No watching sites configured for template {template_id}")
        
    return jsonify({"success": True})


@app.route('/api/templates/stop', methods=['POST'])
@require_auth
def stop_template():
    data = request.json
    template_id = data.get('template_id')
    conf_id = session.get('conf_id')
    if template_id in templates_data:
        template = templates_data[template_id]
        template['status'] = 'stopped'
        
        watching_sites = template.get('watching_sites', [])
        if conf_id and watching_sites:
            multi_pic_poll_dto = {
                "picNum": 1,
                "mode": 1,
                "pollStatus": "CANCEL",
                "subPicPollInfoList": []
            }
            
            for watcher_id in watching_sites:
                conference_manager.set_participant_multi_pic_poll(conf_id, watcher_id, multi_pic_poll_dto)
            
            logger.info(f"Template {template_id} stopped, cancelled poll for {len(watching_sites)} watchers")
    return jsonify({"success": True})


@app.route('/api/templates/delete', methods=['POST'])
@require_auth
def delete_template():
    data = request.json
    template_id = data.get('template_id')
    if template_id in templates_data:
        del templates_data[template_id]
        save_templates()
    return jsonify({"success": True})


@app.route('/api/templates/watchers', methods=['POST'])
@require_auth
def set_template_watchers():
    data = request.json
    template_id = data.get('template_id')
    watchers = data.get('watchers', [])
    
    if template_id in templates_data:
        template = templates_data[template_id]
        template['watching_sites'] = watchers
        
        if template.get('status') == 'running' and conf_id:
            subgroups = template.get('subgroups', [])
            
            if subgroups and watchers:
                subPicPollInfoList = []
                
                pic_num = len(subgroups) if subgroups else 1
                
                for sg in subgroups:
                    main_sites = sg.get('main_sites', [])
                    backup_sites = sg.get('backup_sites', [])
                    all_sites = main_sites + backup_sites
                    
                    if all_sites:
                        participantIds = []
                        for site_id in all_sites:
                            participantIds.append({
                                "participantId": site_id,
                                "streamNumber": 0
                            })
                        
                        while len(participantIds) < pic_num:
                            participantIds.append({
                                "participantId": all_sites[0],
                                "streamNumber": 0
                            })
                        
                        subPicPollInfoList.append({
                            "interval": sg.get('interval', 10),
                            "participantIds": participantIds
                        })
                
                if subPicPollInfoList:
                    multi_pic_poll_dto = {
                        "picNum": pic_num,
                        "mode": 1,
                        "pollStatus": "SET_AND_START",
                        "subPicPollInfoList": subPicPollInfoList
                    }
                    
                    set_count = 0
                    for watcher_id in watchers:
                        result = conference_manager.set_participant_multi_pic_poll(conf_id, watcher_id, multi_pic_poll_dto)
                        if result:
                            set_count += 1
                    
                    logger.info(f"Updated watchers for template {template_id}: {pic_num} pictures, {len(subPicPollInfoList)} rounds, {set_count}/{len(watchers)} watchers")
        
        save_templates()
    
    return jsonify({"success": True})


@app.route('/api/templates/export', methods=['GET'])
@require_auth
def export_templates():
    try:
        import openpyxl
        from openpyxl.styles import Font, Alignment, PatternFill
        
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "轮询配置"
        
        headers = ["轮询分组", "轮询时间(秒)", "主会场", "备用会场"]
        for col, header in enumerate(headers, 1):
            cell = ws.cell(row=1, column=col, value=header)
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
            cell.alignment = Alignment(horizontal='center')
        
        participants = []
        conf_id = session.get('conf_id')
        if conf_id:
            participants = conference_manager.get_conference_participants(conf_id) or []
        
        site_name_map = {}
        for p in participants:
            general = p.get('generalParam', {})
            site_id = general.get('id') or p.get('id') or p.get('participantId', '')
            site_name = general.get('name') or p.get('name') or general.get('uri', '') or site_id
            if site_id:
                site_name_map[site_id] = site_name
        
        row = 2
        for template_id, template in templates_data.items():
            for idx, sg in enumerate(template.get('subgroups', []), 1):
                main_sites = sg.get('main_sites', [])
                backup_sites = sg.get('backup_sites', [])
                
                main_site_names = [site_name_map.get(site_id, site_id) for site_id in main_sites]
                backup_site_names = [site_name_map.get(site_id, site_id) for site_id in backup_sites]
                
                ws.cell(row=row, column=1, value=f"第{idx}组")
                ws.cell(row=row, column=2, value=sg.get('interval', 10))
                ws.cell(row=row, column=3, value=",".join(main_site_names) if main_site_names else "")
                ws.cell(row=row, column=4, value=",".join(backup_site_names) if backup_site_names else "")
                row += 1
        
        for col in range(1, 5):
            ws.column_dimensions[openpyxl.utils.get_column_letter(col)].width = 25
        
        output = io.BytesIO()
        wb.save(output)
        output.seek(0)
        
        return Response(
            output.getvalue(),
            mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            headers={'Content-Disposition': 'attachment;filename=poll_config.xlsx'}
        )
    except Exception as e:
        logger.error(f"Export error: {e}")
        return jsonify({"success": False, "error": str(e)})


@app.route('/api/templates/import', methods=['POST'])
@require_auth
def import_templates():
    try:
        import openpyxl
        
        if 'file' not in request.files:
            return jsonify({"success": False, "error": "没有上传文件"})
        
        file = request.files['file']
        if not file.filename.endswith(('.xlsx', '.xls')):
            return jsonify({"success": False, "error": "请上传Excel文件(.xlsx或.xls)"})
        
        wb = openpyxl.load_workbook(file)
        ws = wb.active
        
        subgroups = []
        current_group_idx = 0
        unmatched_names = []
        matched_pairs = []
        
        all_site_names = []
        site_name_to_id = {}
        
        conf_id = session.get('conf_id')
        if conf_id:
            all_sites = conference_manager.get_conference_participants(conf_id) or []
            for site in all_sites:
                general = site.get('generalParam', {})
                site_name = general.get('name') or site.get('name') or general.get('uri', '')
                site_id = general.get('id') or site.get('id') or site.get('participantId', '')
                if site_name and site_id:
                    site_name_to_id[site_name] = site_id
                    all_site_names.append(site_name)
        
        for row in range(2, ws.max_row + 1):
            group_name = ws.cell(row=row, column=1).value
            interval = ws.cell(row=row, column=2).value
            main_sites_str = ws.cell(row=row, column=3).value or ""
            backup_sites_str = ws.cell(row=row, column=4).value or ""
            
            if not group_name and not main_sites_str:
                continue
            
            try:
                interval = int(interval) if interval else 10
            except:
                interval = 10
            
            main_site_names = [s.strip() for s in str(main_sites_str).split(',') if s.strip()]
            backup_site_names = [s.strip() for s in str(backup_sites_str).split(',') if s.strip()]
            
            main_site_ids = []
            backup_site_ids = []
            
            def find_local_match(name, smc_name_to_id, smc_names):
                clean_name = name.replace(" ", "").lower()
                for smc_n in smc_names:
                    if smc_n.replace(" ", "").lower() == clean_name:
                        return smc_n
                
                import difflib
                matches = difflib.get_close_matches(name, smc_names, n=1, cutoff=0.6)
                if matches:
                    return matches[0]
                return None
            
            for name in main_site_names:
                if name in site_name_to_id:
                    main_site_ids.append(site_name_to_id[name])
                    matched_pairs.append({"import_name": name, "smc_name": name, "method": "exact"})
                else:
                    local_match = find_local_match(name, site_name_to_id, all_site_names)
                    if local_match:
                        main_site_ids.append(site_name_to_id[local_match])
                        matched_pairs.append({"import_name": name, "smc_name": local_match, "method": "fuzzy"})
                    else:
                        unmatched_names.append(name)
            
            for name in backup_site_names:
                if name in site_name_to_id:
                    backup_site_ids.append(site_name_to_id[name])
                    matched_pairs.append({"import_name": name, "smc_name": name, "method": "exact"})
                else:
                    local_match = find_local_match(name, site_name_to_id, all_site_names)
                    if local_match:
                        backup_site_ids.append(site_name_to_id[local_match])
                        matched_pairs.append({"import_name": name, "smc_name": local_match, "method": "fuzzy"})
                    else:
                        unmatched_names.append(name)
            
            current_group_idx += 1
            subgroups.append({
                'id': f'sg_{current_group_idx}',
                'name': group_name or f'第{current_group_idx}组',
                'interval': interval,
                'main_sites': main_site_ids,
                'backup_sites': backup_site_ids
            })
        
        if unmatched_names and config.AI_API_ENABLED and config.AI_API_KEY:
            logger.info(f"Attempting AI matching for {len(unmatched_names)} unmatched site names")
            
            unique_unmatched = list(set(unmatched_names))
            prompt = f"""你是一个帮助视频会议管理员做数据清洗的AI助手。
你的任务是将【Excel导入的简称】映射到【SMC系统的标准名称】。

规则：
1. 请根据拼音、缩写、城市名或机构习惯进行推理
2. 找不到合理匹配的，坚决不要胡编乱造，放在unmatched数组中
3. 只返回JSON格式，不要多余文字

示例：
SMC系统包含：["北京集团总部(主)", "深圳研发中心", "成都-会议室A"]
导入名称：["北京总部", "成都A", "未知地点"]
你应该输出：
{{"matches": {{"北京总部": "北京集团总部(主)", "成都A": "成都-会议室A"}}, "unmatched": ["未知地点"]}}

-------------------
SMC系统中的名称列表：
{json.dumps(all_site_names, ensure_ascii=False)}

导入的未匹配名称：
{json.dumps(unique_unmatched, ensure_ascii=False)}

请严格仅输出JSON格式："""

            try:
                import requests
                from requests.adapters import HTTPAdapter
                from urllib3.util.ssl_ import create_urllib3_context
                import ssl
                
                class TLSAdapter(HTTPAdapter):
                    def init_poolmanager(self, *args, **kwargs):
                        ctx = create_urllib3_context()
                        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
                        ctx.maximum_version = ssl.TLSVersion.TLSv1_3
                        ctx.options |= ssl.OP_NO_SSLv2 | ssl.OP_NO_SSLv3 | ssl.OP_NO_TLSv1 | ssl.OP_NO_TLSv1_1
                        ctx.check_hostname = False
                        ctx.verify_mode = ssl.CERT_NONE
                        kwargs['ssl_context'] = ctx
                        return super().init_poolmanager(*args, **kwargs)
                
                session = requests.Session()
                adapter = TLSAdapter()
                session.mount("https://", adapter)
                session.verify = False
                
                url = config.AI_API_URL
                if not url.endswith('/chat/completions'):
                    url = url.rstrip('/') + '/chat/completions'
                
                headers = {
                    "Authorization": f"Bearer {config.AI_API_KEY}",
                    "Content-Type": "application/json"
                }
                
                body = {
                    "model": config.AI_MODEL,
                    "messages": [
                        {"role": "user", "content": prompt}
                    ],
                    "response_format": {"type": "json_object"},
                    "max_tokens": 1000
                }
                
                response = session.post(url, headers=headers, json=body, timeout=60)
                
                if response.status_code == 200:
                    result = response.json()
                    content = result.get("choices", [{}])[0].get("message", {}).get("content", "")
                    
                    matches = {}
                    try:
                        import re
                        json_match = re.search(r'\{[\s\S]*\}', content)
                        if json_match:
                            json_str = json_match.group()
                            match_result = json.loads(json_str)
                            matches = match_result.get("matches", {})
                        else:
                            logger.warning(f"No JSON found in AI response: {content[:200]}")
                    except json.JSONDecodeError as e:
                        logger.error(f"AI returned invalid JSON: {e}, Content: {content[:200]}")
                    except Exception as e:
                        logger.error(f"AI parsing error: {e}")
                    
                    for import_name, smc_name in matches.items():
                        if smc_name in site_name_to_id:
                            site_id = site_name_to_id[smc_name]
                            matched_pairs.append({
                                "import_name": import_name,
                                "smc_name": smc_name,
                                "site_id": site_id,
                                "method": "ai"
                            })
                            
                            for sg in subgroups:
                                if import_name in main_site_names:
                                    idx = main_site_names.index(import_name)
                                    if idx < len(sg.get('main_sites', [])) or True:
                                        if site_id not in sg['main_sites']:
                                            sg['main_sites'].append(site_id)
                                if import_name in backup_site_names:
                                    if site_id not in sg['backup_sites']:
                                        sg['backup_sites'].append(site_id)
                    
                    logger.info(f"AI matched {len(matched_pairs)} sites")
            except Exception as e:
                logger.error(f"AI matching error: {e}")
        
        if subgroups:
            import uuid
            template_id = str(uuid.uuid4())[:8]
            templates_data[template_id] = {
                'name': f'导入模板_{time.strftime("%Y%m%d_%H%M%S")}',
                'subgroups': subgroups,
                'status': 'stopped',
                'watching_sites': []
            }
            save_templates()
            
            still_unmatched = [n for n in unmatched_names if not any(p['import_name'] == n for p in matched_pairs)]
            
            local_matched = len([p for p in matched_pairs if p.get('method') in ['exact', 'fuzzy']])
            ai_matched = len([p for p in matched_pairs if p.get('method') == 'ai'])
            
            return jsonify({
                "success": True, 
                "template_id": template_id, 
                "groups": len(subgroups),
                "matched_by_local": local_matched,
                "matched_by_ai": ai_matched,
                "matched_pairs": matched_pairs,
                "unmatched": still_unmatched
            })
        
        return jsonify({"success": False, "error": "没有有效的配置数据"})
    except Exception as e:
        logger.error(f"Import error: {e}")
        return jsonify({"success": False, "error": str(e)})


@app.route('/api/ai/config', methods=['GET'])
@require_auth
def get_ai_config():
    return jsonify({
        "success": True,
        "config": {
            "enabled": config.AI_API_ENABLED,
            "provider": config.AI_PROVIDER,
            "model": config.AI_MODEL,
            "apiUrl": config.AI_API_URL,
            "apiKey": config.AI_API_KEY
        }
    })


@app.route('/api/ai/test', methods=['POST'])
def test_ai():
    data = request.json
    provider = data.get('provider', 'openai')
    model = data.get('model', 'gpt-4o')
    api_url = data.get('apiUrl', '')
    api_key = data.get('apiKey', '')
    
    if api_url and not api_url.startswith('http'):
        return jsonify({"success": False, "error": "API地址必须以http或https开头"}), 400
    
    try:
        import requests
        from requests.adapters import HTTPAdapter
        from urllib3.util.retry import Retry
        from urllib3.util.ssl_ import create_urllib3_context
        import ssl
        import base64
        
        class TLSAdapter(HTTPAdapter):
            def init_poolmanager(self, *args, **kwargs):
                ctx = create_urllib3_context()
                ctx.minimum_version = ssl.TLSVersion.TLSv1_2
                ctx.maximum_version = ssl.TLSVersion.TLSv1_3
                ctx.options |= ssl.OP_NO_SSLv2 | ssl.OP_NO_SSLv3 | ssl.OP_NO_TLSv1 | ssl.OP_NO_TLSv1_1
                ctx.check_hostname = True
                ctx.verify_mode = ssl.CERT_REQUIRED
                kwargs['ssl_context'] = ctx
                return super().init_poolmanager(*args, **kwargs)
        
        req_session = requests.Session()
        adapter = TLSAdapter()
        req_session.mount("https://", adapter)
        
        should_verify = True
        if api_url:
            if any(pattern in api_url for pattern in ['10.', 'localhost', '127.0.0.1', '192.168.', '172.']):
                should_verify = False
        req_session.verify = should_verify
        
        test_image_path = os.path.join(os.path.dirname(__file__), 'image.png')
        test_image = None
        
        if os.path.exists(test_image_path):
            with open(test_image_path, 'rb') as f:
                test_image = f.read()
            logger.info(f"Loaded test image from {test_image_path}, size: {len(test_image)} bytes")
        else:
            test_image = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==')
            logger.warning("Test image not found, using minimal placeholder")
        
        image_base64 = base64.b64encode(test_image).decode('utf-8')
        
        if provider in ['openai', 'openai_compatible']:
            if provider == 'openai':
                if api_url:
                    if api_url.rstrip('/').endswith('/chat/completions'):
                        url = api_url.rstrip('/')
                    else:
                        url = f"{api_url.rstrip('/')}/chat/completions"
                else:
                    url = "https://api.openai.com/v1/chat/completions"
            else:
                if api_url.rstrip('/').endswith('/chat/completions'):
                    url = api_url.rstrip('/')
                else:
                    url = f"{api_url.rstrip('/')}/chat/completions"
            
            headers = {
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json"
            }
            body = {
                "model": model,
                "messages": [
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": "请分析这个测试图片，判断画面是否正常。简短回复'连接成功'即可。"},
                            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{image_base64}"}}
                        ]
                    }
                ],
                "max_tokens": 100
            }
            response = req_session.post(url, headers=headers, json=body, timeout=120)
            
        elif provider == 'azure':
            url = f"{api_url.rstrip('/')}/openai/deployments/{model}/chat/completions?api-version=2024-02-15-preview"
            headers = {
                "api-key": api_key,
                "Content-Type": "application/json"
            }
            body = {
                "messages": [
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": "请分析这个测试图片，判断画面是否正常。简短回复'连接成功'即可。"},
                            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{image_base64}"}}
                        ]
                    }
                ],
                "max_tokens": 100
            }
            response = req_session.post(url, headers=headers, json=body, timeout=120)
            
        elif provider == 'ollama':
            url = f"{api_url.rstrip('/')}/api/generate" if api_url else "http://localhost:11434/api/generate"
            headers = {"Content-Type": "application/json"}
            body = {
                "model": model,
                "prompt": "请分析这个测试图片，判断画面是否正常。简短回复'连接成功'即可。",
                "images": [image_base64],
                "stream": False
            }
            response = req_session.post(url, headers=headers, json=body, timeout=120)
            
        else:
            return jsonify({"success": False, "error": "自定义API需要自行实现测试逻辑"})
        
        logger.info(f"AI test response: {response.status_code}")
        
        if response.status_code == 200:
            result = response.json()
            content = ""
            if provider in ['openai', 'openai_compatible', 'azure']:
                content = result.get("choices", [{}])[0].get("message", {}).get("content", "")
            elif provider == 'ollama':
                content = result.get("response", "")
            
            return jsonify({
                "success": True, 
                "message": f"AI连接成功！模型: {model}",
                "response": content[:200]
            })
        else:
            return jsonify({"success": False, "error": f"API返回错误: {response.status_code} - {response.text[:300]}"})
            
    except Exception as e:
        logger.error(f"AI test error: {e}")
        return jsonify({"success": False, "error": str(e)})


@app.route('/api/preview/<participant_id>', methods=['GET'])
@require_auth
def get_preview(participant_id):
    conf_id = session.get('conf_id')
    if not conf_id:
        return jsonify({"error": "No conference selected"}), 400
    
    preview_data = conference_manager.get_participant_preview(conf_id, participant_id)
    if preview_data:
        import base64
        return jsonify({
            "success": True,
            "data": base64.b64encode(preview_data).decode('utf-8')
        })
    return jsonify({"success": False, "error": "Failed to get preview"}), 404


@app.route('/api/monitor/status', methods=['GET'])
@require_auth
def get_monitor_status():
    return jsonify(poll_manager.get_status())


@app.route('/api/monitor/check', methods=['POST'])
@require_auth
def check_site_quality():
    data = request.json
    site_id = data.get('site_id')
    conf_id = session.get('conf_id')
    
    if not conf_id or not site_id:
        return jsonify({"error": "Missing parameters"}), 400
    
    preview_data = conference_manager.get_participant_preview(conf_id, site_id)
    if preview_data:
        result = detector.detect_image_quality(preview_data)
        decode_speed = 40 if config.AI_MODEL and 'GLM' in config.AI_MODEL else 10
        
        if result.get("quality") == "error":
            logger.warning(f"Site {site_id} detected error: {result.get('reason')}")
            
            for template_id, template in templates_data.items():
                if template.get('status') != 'running':
                    continue
                    
                for sg in template.get('subgroups', []):
                    main_sites = sg.get('main_sites', [])
                    backup_sites = sg.get('backup_sites', [])
                    
                    if site_id in main_sites and backup_sites:
                        current_time = time.time()
                        last_switch_time = sg.get('last_switch_time', 0)
                        
                        if current_time - last_switch_time < 10:
                            logger.info(f"Subgroup {sg['id']} is in cooldown. Skip switching.")
                            result['auto_switched'] = False
                            result['cooldown'] = True
                            break
                        
                        sg['last_switch_time'] = current_time
                        
                        backup_site = backup_sites[0]
                        logger.info(f"Auto-switching: {site_id} -> {backup_site}")
                        
                        idx = main_sites.index(site_id)
                        main_sites[idx] = backup_site
                        backup_sites.pop(0)
                        backup_sites.append(site_id)
                        
                        sg['main_sites'] = main_sites
                        sg['backup_sites'] = backup_sites
                        
                        if 'switch_history' not in sg:
                            sg['switch_history'] = []
                        sg['switch_history'].append({
                            'from': site_id,
                            'to': backup_site,
                            'time': current_time,
                            'reason': result.get('reason')
                        })
                        
                        logger.info(f"Updated subgroup {sg['id']}: main={main_sites}, backup={backup_sites}")
                        
                        watching_sites = template.get('watching_sites', [])
                        if watching_sites and conf_id:
                            restart_template_poll(template, template_id, watching_sites, conf_id)
                        
                        save_templates()
                        
                        result['auto_switched'] = True
                        result['backup_site'] = backup_site
                        break
        
        return jsonify({
            "success": True,
            "site_id": site_id,
            "quality": result.get("quality"),
            "reason": result.get("reason"),
            "confidence": result.get("confidence"),
            "decode_speed": decode_speed,
            "auto_switched": result.get("auto_switched", False),
            "backup_site": result.get("backup_site"),
            "cooldown": result.get("cooldown", False)
        })
    return jsonify({"success": False, "error": "Failed to get preview"}), 404


def restart_template_poll(template, template_id, watching_sites, conf_id):
    subgroups = template.get('subgroups', [])
    if not subgroups or not watching_sites:
        return
    
    max_sites = max(len(sg.get('main_sites', []) + sg.get('backup_sites', [])) for sg in subgroups) if subgroups else 0
    pic_num = max_sites if max_sites > 0 else 1
    
    subPicPollInfoList = []
    for sg in subgroups:
        main_sites = sg.get('main_sites', [])
        backup_sites = sg.get('backup_sites', [])
        all_sites = main_sites + backup_sites
        
        if all_sites:
            participantIds = []
            for s_id in all_sites:
                participantIds.append({
                    "participantId": s_id,
                    "streamNumber": 0
                })
            
            while len(participantIds) < pic_num:
                participantIds.append({
                    "participantId": all_sites[0],
                    "streamNumber": 0
                })
            
            subPicPollInfoList.append({
                "interval": sg.get('interval', 10),
                "participantIds": participantIds
            })
    
    if subPicPollInfoList:
        multi_pic_poll_dto = {
            "picNum": pic_num,
            "mode": 1,
            "pollStatus": "SET_AND_START",
            "subPicPollInfoList": subPicPollInfoList
        }
        
        for watcher_id in watching_sites:
            conference_manager.set_participant_multi_pic_poll(conf_id, watcher_id, multi_pic_poll_dto)
        
        logger.info(f"Template {template_id} poll restarted with updated sites")


if __name__ == '__main__':
    import logging
    logging.getLogger('werkzeug').setLevel(logging.WARNING)
    app.run(host=config.SERVER_HOST, port=config.SERVER_PORT, debug=False, threaded=True)
