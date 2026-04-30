import base64
import io
import json
import os
import time
import threading
import logging
import urllib3
from datetime import datetime
from typing import Dict, List, Optional, Any

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('smc_monitor.log', encoding='utf-8'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


class Config:
    SMC_HOST = ""
    SMC_PORT = 443
    SMC_USERNAME = ""
    SMC_PASSWORD = ""
    CHECK_INTERVAL = 3
    DEFAULT_POLL_INTERVAL = 10
    
    AI_API_ENABLED = True
    AI_PROVIDER = "openai_compatible"
    AI_MODEL = "GLM-4.6V-Flash"
    AI_API_URL = ""
    AI_API_KEY = ""
    
    SERVER_HOST = "0.0.0.0"
    SERVER_PORT = 8080
    
    CONFIG_FILE = "ai_config.json"
    
    def save_ai_config(self):
        try:
            config_data = {
                "ai_enabled": self.AI_API_ENABLED,
                "ai_provider": self.AI_PROVIDER,
                "ai_model": self.AI_MODEL,
                "ai_api_url": self.AI_API_URL,
                "ai_api_key": self.AI_API_KEY
            }
            with open(self.CONFIG_FILE, 'w', encoding='utf-8') as f:
                json.dump(config_data, f, ensure_ascii=False, indent=2)
            logger.info(f"AI config saved to {self.CONFIG_FILE}")
        except Exception as e:
            logger.error(f"Failed to save AI config: {e}")
    
    def load_ai_config(self):
        try:
            if os.path.exists(self.CONFIG_FILE):
                with open(self.CONFIG_FILE, 'r', encoding='utf-8') as f:
                    config_data = json.load(f)
                self.AI_API_ENABLED = config_data.get("ai_enabled", self.AI_API_ENABLED)
                self.AI_PROVIDER = config_data.get("ai_provider", self.AI_PROVIDER)
                self.AI_MODEL = config_data.get("ai_model", self.AI_MODEL)
                self.AI_API_URL = config_data.get("ai_api_url", self.AI_API_URL)
                self.AI_API_KEY = config_data.get("ai_api_key", self.AI_API_KEY)
                logger.info(f"AI config loaded from {self.CONFIG_FILE}")
        except Exception as e:
            logger.error(f"Failed to load AI config: {e}")


class SMCAuth:
    def __init__(self, config: Config):
        self.config = config
        self.token: Optional[str] = None
        self.token_expire: int = 0
    
    def get_auth_header(self) -> str:
        credentials = f"{self.config.SMC_USERNAME}:{self.config.SMC_PASSWORD}"
        encoded = base64.b64encode(credentials.encode()).decode()
        return f"Basic {encoded}"
    
    def login(self, session) -> bool:
        try:
            url = f"https://{self.config.SMC_HOST}:{self.config.SMC_PORT}/conf-portal/tokens"
            headers = {"Authorization": self.get_auth_header()}
            
            logger.info(f"Attempting login to {url}")
            response = session.get(url, headers=headers, verify=False, timeout=30)
            
            logger.info(f"Login response status: {response.status_code}")
            
            if response.status_code == 200:
                data = response.json()
                self.token = data.get("uuid")
                self.token_expire = data.get("expire", 0)
                logger.info(f"Login successful, token expires at {datetime.fromtimestamp(self.token_expire/1000)}")
                return True
            else:
                logger.error(f"Login failed: {response.status_code} - {response.text}")
                self.last_error = f"HTTP {response.status_code}: {response.text[:200]}"
                return False
        except Exception as e:
            logger.error(f"Login error: {e}")
            self.last_error = str(e)
            return False
    
    def get_last_error(self) -> str:
        return getattr(self, 'last_error', 'Unknown error')
    
    def is_token_valid(self) -> bool:
        if not self.token:
            return False
        return time.time() * 1000 < self.token_expire - 60000
    
    def get_token_header(self) -> Dict[str, str]:
        if not self.is_token_valid():
            return {}
        return {"Token": self.token}
    
    def get_auth_headers(self) -> Dict[str, str]:
        headers = {}
        token = self.get_token_header()
        if token:
            headers.update(token)
        headers["Content-type"] = "application/json;charset=UTF-8"
        return headers


class ConferenceManager:
    def __init__(self, config: Config, auth: SMCAuth):
        self.config = config
        self.auth = auth
        self.session = None
        
    def create_session(self):
        import requests
        self.session = requests.Session()
        self.session.verify = False
    
    def get_conferences(self) -> List[Dict]:
        if not self.session:
            self.create_session()
            
        if not self.auth.is_token_valid():
            self.auth.login(self.session)
            
        all_conferences = []
        
        try:
            urls = [
                ("POST", f"https://{self.config.SMC_HOST}:{self.config.SMC_PORT}/conf-portal/conferences/conditions?page=0&size=100", 
                 {"active": True, "keyword": "", "organizationId": "", "startTime": "", "endTime": "", "showCurrentOrg": "1"}),
            ]
            
            for method, url, body in urls:
                try:
                    headers = self.auth.get_auth_headers()
                    
                    logger.info(f"Fetching conferences from: {method} {url} with body: {body}")
                    
                    if method == "POST":
                        response = self.session.post(url, headers=headers, json=body, timeout=30)
                    else:
                        response = self.session.get(url, headers=headers, timeout=30)
                        
                    logger.info(f"Response status: {response.status_code}, body: {response.text[:500] if response.text else 'empty'}")
                    
                    if response.status_code == 200:
                        data = response.json()
                        conf_list = data.get("content", [])
                        logger.info(f"Found {len(conf_list)} conferences in {url}")
                        all_conferences.extend(conf_list)
                    else:
                        logger.warning(f"Get conferences from {url} failed: {response.status_code} - {response.text[:200]}")
                except Exception as e:
                    logger.warning(f"Get conferences error from {url}: {e}")
            
            seen = set()
            unique_conferences = []
            for conf in all_conferences:
                conf_id = conf.get("id") or conf.get("conferenceId")
                if conf_id and conf_id not in seen:
                    seen.add(conf_id)
                    unique_conferences.append(conf)
            
            logger.info(f"Total conferences: {len(unique_conferences)}")
            return unique_conferences
            
        except Exception as e:
            logger.error(f"Get conferences error: {e}")
            return []
    
    def get_conference_participants(self, conference_id: str) -> List[Dict]:
        if not self.session:
            self.create_session()
            
        if not self.auth.is_token_valid():
            self.auth.login(self.session)
            
        all_participants = []
        
        try:
            urls = [
                ("POST", f"https://{self.config.SMC_HOST}:{self.config.SMC_PORT}/conf-portal/online/conferences/{conference_id}/participants/conditions?page=0&size=100", 
                 {}),
                ("GET", f"https://{self.config.SMC_HOST}:{self.config.SMC_PORT}/conf-portal/conferences/{conference_id}/participants?page=0&size=100",
                 None),
            ]
            
            for method, url, body in urls:
                try:
                    headers = self.auth.get_auth_headers()
                    
                    logger.info(f"Fetching participants from: {method} {url}")
                    
                    if method == "POST":
                        response = self.session.post(url, headers=headers, json=body, timeout=30)
                    else:
                        response = self.session.get(url, headers=headers, timeout=30)
                        
                    logger.info(f"Participants response: {response.status_code}, body: {response.text[:500] if response.text else 'empty'}")
                    
                    if response.status_code == 200:
                        data = response.json()
                        participants = data.get("content", [])
                        logger.info(f"Found {len(participants)} participants from {url}")
                        all_participants.extend(participants)
                    else:
                        logger.warning(f"Get participants from {url} failed: {response.status_code} - {response.text[:200]}")
                except Exception as e:
                    logger.error(f"Error fetching participants from {url}: {e}")
            
            seen = set()
            unique_participants = []
            for p in all_participants:
                pid = p.get('id') or p.get('participantId') or (p.get('generalParam', {}).get('id'))
                if pid and pid not in seen:
                    seen.add(pid)
                    unique_participants.append(p)
            
            logger.info(f"Total unique participants: {len(unique_participants)}")
            return unique_participants
            
        except Exception as e:
            logger.error(f"Get participants error: {e}")
            return []
    
    def get_participant_preview(self, conference_id: str, participant_id: str) -> Optional[bytes]:
        if not self.session:
            self.create_session()
            
        if not self.auth.is_token_valid():
            self.auth.login(self.session)
            
        try:
            url = f"https://{self.config.SMC_HOST}:{self.config.SMC_PORT}/conf-portal/online/conferences/{conference_id}/participants/{participant_id}/previewImage?type=MAIN_STREAM_SEND"
            headers = self.auth.get_auth_headers()
            
            response = self.session.get(url, headers=headers, timeout=30)
            
            if response.status_code == 200:
                try:
                    result = response.json()
                    logger.info(f"Preview API response for {participant_id}: type={result.get('type')}, data_len={len(result.get('data', ''))}")
                    if result and "data" in result:
                        image_base64 = result["data"]
                        if image_base64:
                            return base64.b64decode(image_base64)
                        else:
                            logger.warning(f"Preview data is empty for {participant_id}")
                    else:
                        logger.warning(f"Preview response missing data field: {result}")
                except Exception as json_err:
                    logger.error(f"Failed to parse preview response as JSON: {json_err}")
                    logger.info(f"Raw response content length: {len(response.content)}")
                return None
            else:
                logger.error(f"Get preview failed: {response.status_code} - {response.text[:200]}")
                return None
        except Exception as e:
            logger.error(f"Get preview error: {e}")
            return None
    
    def start_multi_pic_poll(self, conference_id: str, site_ids: List[str], pic_num: int, interval: int = 10) -> bool:
        if not self.session:
            self.create_session()
            
        if not self.auth.is_token_valid():
            self.auth.login(self.session)
            
        try:
            url = f"https://{self.config.SMC_HOST}:{self.config.SMC_PORT}/conf-portal/online/conferences/{conference_id}/multiPicPoll"
            headers = self.auth.get_auth_headers()
            
            if not site_ids:
                logger.error("No sites to poll")
                return False
            
            actual_pic_num = min(pic_num, len(site_ids))
            
            subPicPollInfoList = []
            for pic_idx in range(actual_pic_num):
                participantIds = []
                for i in range(pic_idx, len(site_ids), actual_pic_num):
                    participantIds.append({
                        "participantId": site_ids[i],
                        "streamNumber": 0
                    })
                if participantIds:
                    subPicPollInfoList.append({
                        "interval": interval,
                        "participantIds": participantIds
                    })
            
            if not subPicPollInfoList:
                logger.error("No valid sub-pictures to poll")
                return False
            
            body = {
                "picNum": len(subPicPollInfoList),
                "mode": 1,
                "subPicPollInfoList": subPicPollInfoList,
                "pollStatus": "SET_AND_START"
            }
            
            logger.info(f"Starting multi-pic poll: POST {url} with body: {body}")
            
            response = self.session.post(url, headers=headers, json=body, timeout=30)
            
            logger.info(f"Multi-pic poll response: {response.status_code}")
            
            if response.status_code in [200, 204]:
                logger.info(f"Multi-pic poll started: {len(subPicPollInfoList)} pictures, {len(site_ids)} sites total")
                return True
            else:
                logger.error(f"Start multi-pic poll failed: {response.status_code} - {response.text[:500]}")
                return False
        except Exception as e:
            logger.error(f"Start multi-pic poll error: {e}")
            return False
    
    def stop_multi_pic_poll(self, conference_id: str) -> bool:
        if not self.session:
            self.create_session()
            
        if not self.auth.is_token_valid():
            self.auth.login(self.session)
            
        try:
            url = f"https://{self.config.SMC_HOST}:{self.config.SMC_PORT}/conf-portal/online/conferences/{conference_id}/multiPicPoll"
            headers = self.auth.get_auth_headers()
            
            body = {
                "pollStatus": "CANCEL"
            }
            
            logger.info(f"Stopping multi-pic poll: POST {url}")
            
            response = self.session.post(url, headers=headers, json=body, timeout=30)
            
            logger.info(f"Stop multi-pic poll response: {response.status_code}")
            
            if response.status_code in [200, 204]:
                logger.info(f"Multi-pic poll stopped successfully")
                return True
            else:
                logger.error(f"Stop multi-pic poll failed: {response.status_code} - {response.text[:500]}")
                return False
        except Exception as e:
            logger.error(f"Stop multi-pic poll error: {e}")
            return False
    
    def get_broadcast_poll_status(self, conference_id: str) -> Optional[Dict]:
        if not self.session:
            self.create_session()
            
        if not self.auth.is_token_valid():
            self.auth.login(self.session)
            
        try:
            url = f"https://{self.config.SMC_HOST}:{self.config.SMC_PORT}/conf-portal/online/conferences/{conference_id}/multiPicPoll"
            headers = self.auth.get_auth_headers()
            
            response = self.session.get(url, headers=headers, timeout=30)
            
            if response.status_code == 200:
                return response.json()
            else:
                logger.error(f"Get multi-pic poll status failed: {response.status_code}")
                return None
        except Exception as e:
            logger.error(f"Get multi-pic poll status error: {e}")
            return None
    
    def set_participant_fellow(self, conference_id: str, participant_id: str, source_id: str) -> bool:
        if not self.session:
            self.create_session()
            
        if not self.auth.is_token_valid():
            self.auth.login(self.session)
            
        try:
            url = f"https://{self.config.SMC_HOST}:{self.config.SMC_PORT}/conf-portal/online/conferences/{conference_id}/participants/{participant_id}/fellow"
            headers = self.auth.get_auth_headers()
            
            body = {"sourceId": source_id}
            
            logger.info(f"Setting participant fellow: POST {url} with body: {body}")
            
            response = self.session.post(url, headers=headers, json=body, timeout=30)
            
            logger.info(f"Set participant fellow response: {response.status_code}")
            
            if response.status_code in [200, 204]:
                logger.info(f"Participant {participant_id} now follows {source_id}")
                return True
            else:
                logger.error(f"Set participant fellow failed: {response.status_code} - {response.text[:500]}")
                return False
        except Exception as e:
            logger.error(f"Set participant fellow error: {e}")
            return False
    
    def get_current_broadcaster(self, conference_id: str) -> Optional[str]:
        if not self.session:
            self.create_session()
            
        if not self.auth.is_token_valid():
            self.auth.login(self.session)
            
        try:
            url = f"https://{self.config.SMC_HOST}:{self.config.SMC_PORT}/conf-portal/online/conferences/{conference_id}/multiPicPoll"
            headers = self.auth.get_auth_headers()
            
            response = self.session.get(url, headers=headers, timeout=30)
            
            if response.status_code == 200:
                data = response.json()
                subPicPollInfoList = data.get("subPicPollInfoList", [])
                if subPicPollInfoList:
                    first_pic = subPicPollInfoList[0]
                    participant_ids = first_pic.get("participantIds", [])
                    if participant_ids:
                        broadcaster = participant_ids[0].get("participantId")
                        logger.info(f"Current broadcaster from multiPicPoll: {broadcaster}")
                        return broadcaster
                logger.warning(f"No broadcaster found in multiPicPoll status")
                return None
            else:
                logger.error(f"Get multiPicPoll status failed: {response.status_code}")
                return None
        except Exception as e:
            logger.error(f"Get current broadcaster error: {e}")
            return None
    
    def set_participant_multi_pic_poll(self, conference_id: str, participant_id: str, multi_pic_poll_dto: Dict) -> bool:
        if not self.session:
            self.create_session()
            
        if not self.auth.is_token_valid():
            self.auth.login(self.session)
            
        try:
            url = f"https://{self.config.SMC_HOST}:{self.config.SMC_PORT}/conf-portal/online/conferences/{conference_id}/participants/participantMultiPicPoll"
            headers = self.auth.get_auth_headers()
            
            body = {
                "participantId": participant_id,
                "chairmanPoll": False,
                "multiPicPollDto": multi_pic_poll_dto
            }
            
            logger.info(f"Setting participant multi-pic poll: POST {url} for participant {participant_id}")
            
            response = self.session.post(url, headers=headers, json=body, timeout=30)
            
            logger.info(f"Set participant multi-pic poll response: {response.status_code}")
            
            if response.status_code in [200, 204]:
                logger.info(f"Participant {participant_id} now watching multi-pic poll")
                return True
            else:
                logger.error(f"Set participant multi-pic poll failed: {response.status_code} - {response.text[:500]}")
                return False
        except Exception as e:
            logger.error(f"Set participant multi-pic poll error: {e}")
            return False


class PollGroup:
    def __init__(self, group_id: str, name: str, poll_interval: int = 10):
        self.group_id = group_id
        self.name = name
        self.poll_interval = poll_interval
        self.main_sites: List[str] = []
        self.backup_sites: List[str] = []
        self.current_index = 0
        self.current_site = None
        self.watching_sites: List[str] = []
        self.status = "stopped"
        self.last_check_time = None
        self.site_status: Dict[str, Dict] = {}
        
    def add_main_site(self, site_id: str):
        if site_id not in self.main_sites:
            self.main_sites.append(site_id)
            self.site_status[site_id] = {"status": "normal", "last_check": None}
    
    def add_backup_site(self, site_id: str):
        if site_id not in self.backup_sites:
            self.backup_sites.append(site_id)
            self.site_status[site_id] = {"status": "normal", "last_check": None}
    
    def get_current_site(self) -> Optional[str]:
        if not self.main_sites:
            return None
        
        if self.current_index >= len(self.main_sites):
            self.current_index = 0
            
        self.current_site = self.main_sites[self.current_index]
        
        site_info = self.site_status.get(self.current_site, {})
        if site_info.get("status") == "error":
            backup = self.get_backup_site()
            if backup:
                self.current_site = backup
                
        return self.current_site
    
    def get_backup_site(self) -> Optional[str]:
        for site in self.backup_sites:
            site_info = self.site_status.get(site, {})
            if site_info.get("status") == "normal":
                return site
        return self.backup_sites[0] if self.backup_sites else None
    
    def next_site(self):
        if self.main_sites:
            self.current_index = (self.current_index + 1) % len(self.main_sites)
    
    def get_all_sites(self) -> List[str]:
        return self.main_sites + self.backup_sites
    
    def update_site_status(self, site_id: str, status: str):
        if site_id in self.site_status:
            self.site_status[site_id]["status"] = status
            self.site_status[site_id]["last_check"] = datetime.now().isoformat()


class AIDetector:
    def __init__(self, config: Config):
        self.config = config
        self.enabled = config.AI_API_ENABLED
        
    def detect_image_quality(self, image_data: bytes) -> Dict[str, Any]:
        if not self.enabled:
            return self._simple_detection(image_data)
            
        provider = getattr(self.config, 'AI_PROVIDER', 'openai')
        model = getattr(self.config, 'AI_MODEL', 'gpt-4o')
        api_url = self.config.AI_API_URL
        api_key = self.config.AI_API_KEY
        
        try:
            import requests
            import base64
            
            image_base64 = base64.b64encode(image_data).decode('utf-8')
            
            if provider in ['openai', 'openai_compatible']:
                return self._call_openai(api_url, api_key, model, image_base64, provider)
            elif provider == 'azure':
                return self._call_azure(api_url, api_key, model, image_base64)
            elif provider == 'ollama':
                return self._call_ollama(api_url, model, image_base64)
            else:
                return self._simple_detection(image_data)
                
        except Exception as e:
            logger.error(f"AI detection error: {e}")
            return self._simple_detection(image_data)
    
    def _call_openai(self, api_url: str, api_key: str, model: str, image_base64: str, provider: str = 'openai') -> Dict[str, Any]:
        import requests
        from requests.adapters import HTTPAdapter
        from urllib3.util.ssl_ import create_urllib3_context
        import ssl
        
        if api_url and not api_url.startswith('http'):
            return {"quality": "error", "reason": "API地址必须以http或https开头", "confidence": 0.0}
        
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
                    "role": "system",
                    "content": "你是一个专业的视频会议画面质量监控AI助手。请分析这张视频会议的实时截图，判断摄像头或网络是否存在严重故障。"
                },
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": """【核心判定标准】：

1. 严重故障 (error)：
   - 黑屏/蓝屏：画面90%以上是纯色（即使带有少量的会议时间戳、会议室名字幕、或者会议软件的默认头像，只要没有真实的视频图像，都算黑屏 error）
   - 严重花屏/马赛克：画面像素完全撕裂、扭曲变形、大面积绿块
   - 摄像头未开启：显示禁止图标或系统默认的占位背景

2. 轻微异常 (warning)：画面模糊、逆光、光线过暗但能看清人影

3. 正常 (normal)：能看到清晰的与会人员或会议室实景

请严格仅输出以下JSON格式，不要包含任何Markdown标记或多余解释：
{"quality": "error或warning或normal", "reason": "如：纯黑屏带有白色字幕", "confidence": 0.95}"""
                        },
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:image/jpeg;base64,{image_base64}"}
                        }
                    ]
                }
            ],
            "max_tokens": 150
        }
        
        response = req_session.post(url, headers=headers, json=body, timeout=60)
        
        if response.status_code == 200:
            result = response.json()
            content = result.get("choices", [{}])[0].get("message", {}).get("content", "")
            try:
                import json
                import re
                json_match = re.search(r'\{[^}]+\}', content)
                if json_match:
                    return json.loads(json_match.group())
            except:
                pass
            return {"quality": "normal", "reason": "ai_analyzed", "confidence": 0.8}
        else:
            logger.warning(f"OpenAI API failed: {response.status_code}")
            return {"quality": "unknown", "reason": "api_error", "confidence": 0.5}
    
    def _call_azure(self, api_url: str, api_key: str, model: str, image_base64: str) -> Dict[str, Any]:
        import requests
        
        if api_url and not api_url.startswith('http'):
            return {"quality": "error", "reason": "API地址必须以http或https开头", "confidence": 0.0}
        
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
                        {
                            "type": "text",
                            "text": "请分析这个视频会议画面。判断是否存在以下问题：1.黑屏 2.马赛克 3.画面模糊 4.画面正常。请用JSON格式回复：{\"quality\":\"normal|warning|error\",\"reason\":\"原因\",\"confidence\":0.9}"
                        },
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:image/jpeg;base64,{image_base64}"}
                        }
                    ]
                }
            ],
            "max_tokens": 100
        }
        
        should_verify = not any(pattern in api_url for pattern in ['10.', 'localhost', '127.0.0.1', '192.168.', '172.']) if api_url else True
        response = requests.post(url, headers=headers, json=body, timeout=30, verify=should_verify)
        
        if response.status_code == 200:
            result = response.json()
            content = result.get("choices", [{}])[0].get("message", {}).get("content", "")
            try:
                import json
                import re
                json_match = re.search(r'\{[^}]+\}', content)
                if json_match:
                    return json.loads(json_match.group())
            except:
                pass
            return {"quality": "normal", "reason": "ai_analyzed", "confidence": 0.8}
        else:
            logger.warning(f"Azure API failed: {response.status_code}")
            return {"quality": "unknown", "reason": "api_error", "confidence": 0.5}
    
    def _call_ollama(self, api_url: str, model: str, image_base64: str) -> Dict[str, Any]:
        import requests
        
        if api_url and not api_url.startswith('http'):
            return {"quality": "error", "reason": "API地址必须以http或https开头", "confidence": 0.0}
        
        url = f"{api_url.rstrip('/')}/api/generate" if api_url else "http://localhost:11434/api/generate"
        headers = {"Content-Type": "application/json"}
        
        body = {
            "model": model,
            "prompt": "请分析这个视频会议画面。判断是否存在以下问题：1.黑屏 2.马赛克 3.画面模糊 4.画面正常。请用JSON格式回复：{\"quality\":\"normal|warning|error\",\"reason\":\"原因\",\"confidence\":0.9}",
            "images": [image_base64],
            "stream": False
        }
        
        should_verify = not any(pattern in url for pattern in ['10.', 'localhost', '127.0.0.1', '192.168.', '172.'])
        response = requests.post(url, headers=headers, json=body, timeout=30, verify=should_verify)
        
        if response.status_code == 200:
            result = response.json()
            content = result.get("response", "")
            try:
                import json
                import re
                json_match = re.search(r'\{[^}]+\}', content)
                if json_match:
                    return json.loads(json_match.group())
            except:
                pass
            return {"quality": "normal", "reason": "ai_analyzed", "confidence": 0.8}
        else:
            logger.warning(f"Ollama API failed: {response.status_code}")
            return {"quality": "unknown", "reason": "api_error", "confidence": 0.5}
    
    def _simple_detection(self, image_data: bytes) -> Dict[str, Any]:
        try:
            if not image_data:
                logger.warning("Simple detection: no image data")
                return {
                    "quality": "error",
                    "reason": "no_image_data",
                    "confidence": 0.95
                }
            
            if len(image_data) < 100:
                logger.warning(f"Simple detection: image data too small ({len(image_data)} bytes)")
                return {
                    "quality": "error",
                    "reason": "image_data_too_small",
                    "confidence": 0.95
                }
            
            logger.info(f"Simple detection: processing {len(image_data)} bytes")
            
            from PIL import Image
            
            img = Image.open(io.BytesIO(image_data))
            img.load()
            
            width, height = img.size
            logger.info(f"Simple detection: image size {width}x{height}, mode {img.mode}")
            
            if width < 100 or height < 100:
                return {
                    "quality": "error",
                    "reason": "image_too_small",
                    "confidence": 0.95
                }
            
            img_gray = img.convert('L')
            pixels = list(img_gray.getdata())
            
            sample_pixels = pixels[:min(1000, len(pixels))]
            unique_colors = len(set(sample_pixels))
            
            if unique_colors < 10:
                return {
                    "quality": "error",
                    "reason": "likely_black_screen",
                    "confidence": 0.9
                }
            
            if len(sample_pixels) > 0:
                avg = sum(sample_pixels) / len(sample_pixels)
                variance = sum((p - avg)**2 for p in sample_pixels) / len(sample_pixels)
            else:
                variance = 0
            
            if variance < 100:
                return {
                    "quality": "warning",
                    "reason": "low_variance_possible_mosaic",
                    "confidence": 0.7
                }
            
            return {
                "quality": "normal",
                "reason": "normal",
                "confidence": 0.95
            }
            
        except Exception as e:
            logger.error(f"Simple detection error: {e}")
            return {
                "quality": "error",
                "reason": f"detection_failed: {str(e)[:50]}",
                "confidence": 0.5
            }


class PollManager:
    def __init__(self, config: Config, conference_manager: ConferenceManager, detector: AIDetector):
        self.config = config
        self.conference_manager = conference_manager
        self.detector = detector
        self.poll_groups: Dict[str, PollGroup] = {}
        self.running = False
        self.check_thread: Optional[threading.Thread] = None
        self.current_conference_id: Optional[str] = None
        self.site_mapping: Dict[str, Dict] = {}
        
    def set_conference(self, conference_id: str):
        self.current_conference_id = conference_id
        self._load_sites()
        
    def _load_sites(self):
        if not self.current_conference_id:
            return
            
        participants = self.conference_manager.get_conference_participants(self.current_conference_id)
        
        self.site_mapping = {}
        for p in participants:
            general = p.get('generalParam', {})
            state = p.get('state', {})
            site_id = general.get('id') or p.get('id') or p.get('participantId', '')
            name = general.get('name') or p.get('name') or general.get('uri', '')
            is_online = state.get('online', False) if state else p.get('online', False)
            if site_id:
                self.site_mapping[site_id] = {
                    "name": name,
                    "id": site_id,
                    "status": "online" if is_online else "offline"
                }
                
        logger.info(f"Loaded {len(self.site_mapping)} sites")
        
    def create_poll_group(self, group_id: str, name: str, poll_interval: int = 10) -> PollGroup:
        group = PollGroup(group_id, name, poll_interval)
        self.poll_groups[group_id] = group
        return group
    
    def delete_poll_group(self, group_id: str):
        if group_id in self.poll_groups:
            del self.poll_groups[group_id]
            
    def start_poll(self, group_id: str):
        if group_id in self.poll_groups:
            self.poll_groups[group_id].status = "running"
            self.running = True
            
            if not self.check_thread or not self.check_thread.is_alive():
                self.check_thread = threading.Thread(target=self._monitor_loop, daemon=True)
                self.check_thread.start()
                
    def stop_poll(self, group_id: str):
        if group_id in self.poll_groups:
            self.poll_groups[group_id].status = "stopped"
            
        if all(g.status == "stopped" for g in self.poll_groups.values()):
            self.running = False
            
    def _monitor_loop(self):
        while self.running:
            for group in self.poll_groups.values():
                if group.status != "running":
                    continue
                    
                current_site = group.get_current_site()
                if not current_site:
                    continue
                    
                preview = self.conference_manager.get_participant_preview(
                    self.current_conference_id,
                    current_site
                )
                
                if preview:
                    result = self.detector.detect_image_quality(preview)
                    
                    if result.get("quality") == "error":
                        group.update_site_status(current_site, "error")
                        logger.warning(f"Site {current_site} detected error: {result.get('reason')}")
                        
                        backup_site = group.get_backup_site()
                        if backup_site and backup_site != current_site:
                            logger.info(f"Switching to backup site: {backup_site}")
                            group.current_site = backup_site
                            group.update_site_status(backup_site, "active")
                        else:
                            group.next_site()
                    else:
                        group.update_site_status(current_site, "normal")
                        group.next_site()
                else:
                    group.update_site_status(current_site, "error")
                    
            time.sleep(self.config.CHECK_INTERVAL)
            
    def get_status(self) -> Dict:
        status = {
            "conference_id": self.current_conference_id,
            "running": self.running,
            "groups": {}
        }
        
        for gid, group in self.poll_groups.items():
            status["groups"][gid] = {
                "name": group.name,
                "status": group.status,
                "poll_interval": group.poll_interval,
                "current_site": group.current_site,
                "main_sites": group.main_sites,
                "backup_sites": group.backup_sites,
                "watching_sites": group.watching_sites,
                "site_status": group.site_status
            }
            
        return status
    
    def add_site_to_group(self, group_id: str, site_id: str, is_backup: bool = False):
        if group_id in self.poll_groups:
            if is_backup:
                self.poll_groups[group_id].add_backup_site(site_id)
            else:
                self.poll_groups[group_id].add_main_site(site_id)
                
    def remove_site_from_group(self, group_id: str, site_id: str):
        if group_id in self.poll_groups:
            group = self.poll_groups[group_id]
            if site_id in group.main_sites:
                group.main_sites.remove(site_id)
            if site_id in group.backup_sites:
                group.backup_sites.remove(site_id)
                
    def add_watcher(self, group_id: str, site_id: str):
        if group_id in self.poll_groups:
            if site_id not in self.poll_groups[group_id].watching_sites:
                self.poll_groups[group_id].watching_sites.append(site_id)
                
    def remove_watcher(self, group_id: str, site_id: str):
        if group_id in self.poll_groups:
            if site_id in self.poll_groups[group_id].watching_sites:
                self.poll_groups[group_id].watching_sites.remove(site_id)
