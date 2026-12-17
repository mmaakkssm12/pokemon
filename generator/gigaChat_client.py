#!/usr/bin/env python3
"""Клиент GigaChat API (Sber): OAuth по Authorization key, чат, батч-запрос текстов записей.

Ключ хранится в .env (GIGACHAT_AUTH_KEY) или в переменных окружения и в
репозиторий не попадает. Клиент используется только при генерации текстов
(флаг --text-source gigachat); координаты через API не создаются.
"""
import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]


def load_dotenv(path=None):
    path = pathlib.Path(path) if path else (ROOT / ".env")
    if not path.exists():
        return {}
    out = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        v = v.strip().strip('"').strip("'")
        out[k.strip()] = v
    return out


def env_get(name):
    v = os.environ.get(name)
    if v:
        return v
    return load_dotenv().get(name)


class GigaChatError(RuntimeError):
    pass


# повторять бессмысленно: неверный ключ, нет доступа, нет средств
class GigaChatFatalError(GigaChatError):
    pass


# 429: превышен лимит одновременных потоков, нужно подождать
class GigaChatRateLimit(GigaChatError):
    def __init__(self, message, retry_after=None):
        super().__init__(message)
        self.retry_after = retry_after


class GigaChat:
    """Клиент GigaChat API: OAuth по Authorization key, чат через api.giga.chat."""

    OAUTH_URL = os.environ.get("GIGACHAT_OAUTH_URL",
                               "https://ngw.devices.sberbank.ru:9443/api/v2/oauth")
    CHAT_URLS = [
        os.environ.get("GIGACHAT_CHAT_URL") or "https://api.giga.chat/v1/chat/completions",
        os.environ.get("GIGACHAT_CHAT_URL_OLD") or "https://gigachat.devices.sberbank.ru/api/v1/chat/completions",
    ]
    MODEL = "GigaChat"

    def __init__(self):
        self.key = self._clean_key(env_get("GIGACHAT_AUTH_KEY")
                                   or env_get("GIGACHAT_API_KEY") or "")
        self._requests = None
        self._token = None
        self.chat_url = None
        if self.key:
            try:
                import requests
                from urllib3.exceptions import InsecureRequestWarning
                requests.packages.urllib3.disable_warnings(InsecureRequestWarning)
                self._requests = requests
            except ImportError:
                print("[GigaChat] нет пакета requests — установите: "
                      "pip install -r generator/requirements.txt", file=sys.stderr)

    @staticmethod
    def _clean_key(value):
        key = (value or "").lstrip("\ufeff").strip().strip('"').strip("'").strip()
        if key.lower().startswith("basic "):
            key = key[6:].strip()
        return key

    def model_name(self):
        return (env_get("GIGACHAT_MODEL") or self.MODEL).strip()

    @property
    def available(self):
        return bool(self.key and self._requests)

    def key_problem(self):
        if not self.key:
            return "ключ не задан"
        try:
            self.key.encode("ascii")
        except UnicodeEncodeError:
            return ("в ключе не-ASCII символы — в .env осталась заготовка "
                    "«вставьте_ключ_сюда»; впишите ключ из личного кабинета")
        return None

    def _sber_auth(self):
        import uuid
        if self._token:
            return self._token
        r = self._requests.post(
            self.OAUTH_URL,
            headers={"Authorization": f"Basic {self.key}", "RqUID": str(uuid.uuid4()),
                     "Content-Type": "application/x-www-form-urlencoded",
                     "Accept": "application/json"},
            data={"scope": "GIGACHAT_API_PERS"}, verify=False, timeout=30)
        if r.status_code != 200:
            raise GigaChatFatalError(
                f"OAuth Sber {r.status_code}: {(r.text or '').strip()[:200]} "
                "— ключ не подошёл (нужен Authorization key = base64 от "
                "client_id:client_secret из developers.sber.ru)")
        self._token = r.json()["access_token"]
        return self._token

    def chat(self, prompt, max_tokens=700, temperature=0.8):
        if not self._token:
            self._sber_auth()
        urls = [self.chat_url] if self.chat_url else self.CHAT_URLS
        last = None
        for url in urls:
            r = self._requests.post(
                url,
                headers={"Authorization": f"Bearer {self._token}",
                         "Content-Type": "application/json"},
                json={"model": self.model_name(),
                      "messages": [{"role": "user", "content": prompt}],
                      "max_tokens": max_tokens, "temperature": temperature},
                verify=False, timeout=90)
            if r.status_code == 401:
                self._token = None
                return self._chat_retry(prompt, max_tokens, temperature)
            if r.status_code == 402:
                raise GigaChatFatalError(
                    "Sber chat 402 Payment Required — пакет токенов GigaChat исчерпан "
                    f"или тариф не покрывает запросы: {(r.text or '').strip()[:200]}")
            if r.status_code == 429:
                raise self._rate_limit(r)
            if r.status_code == 200:
                self.chat_url = url
                return r.json()["choices"][0]["message"]["content"].strip()
            last = r
        raise GigaChatError(f"Sber chat {last.status_code}: {(last.text or '').strip()[:200]}")

    @staticmethod
    def _rate_limit(r):
        ra = None
        try:
            hdr = (getattr(r, "headers", None) or {}).get("Retry-After")
            if hdr is not None:
                ra = float(str(hdr).strip())
        except Exception:
            ra = None
        return GigaChatRateLimit(
            f"Sber chat 429 Too Many Requests — превышен лимит одновременных потоков "
            f"(у физлиц GIGACHAT_API_PERS — 1 поток): {(r.text or '').strip()[:120]}",
            retry_after=ra)

    def _chat_retry(self, prompt, max_tokens, temperature):
        self._sber_auth()
        r = self._requests.post(
            self.chat_url or self.CHAT_URLS[0],
            headers={"Authorization": f"Bearer {self._token}",
                     "Content-Type": "application/json"},
            json={"model": self.model_name(),
                  "messages": [{"role": "user", "content": prompt}],
                  "max_tokens": max_tokens, "temperature": temperature},
            verify=False, timeout=90)
        if r.status_code == 401:
            raise GigaChatError("Sber chat 401 Unauthorized — токен не принят")
        if r.status_code == 402:
            raise GigaChatFatalError(
                f"Sber chat 402 Payment Required: {(r.text or '').strip()[:200]}")
        if r.status_code == 429:
            raise self._rate_limit(r)
        if r.status_code != 200:
            raise GigaChatError(f"Sber chat {r.status_code}: {(r.text or '').strip()[:200]}")
        return r.json()["choices"][0]["message"]["content"].strip()

    # items: [(тип, среда, редкость, НП)] → [(name_orig, name_ru, description) или None]
    def batch(self, items):
        lines = "\n".join(
            f"{i + 1}. тип={t}; среда={h}; редкость={r}; НП={p}"
            for i, (t, h, r, p) in enumerate(items))
        prompt = (
            "Ты пишешь записи каталога покемонов «Покемоны на территории Коми».\n"
            "Для каждой строки придумай английское название (1 слово, без пробелов), "
            "русское название (2–3 слова) и описание (до 18 слов) на русском.\n"
            "Ответ строго в формате: номер|английское|русское|описание — по одной строке "
            "на запись, без нумерации иначе.\n\n" + lines)
        text = self.chat(prompt, max_tokens=400 + 110 * len(items))
        out = [None] * len(items)
        for ln in text.splitlines():
            ln = ln.strip()
            if not ln or ln.count("|") < 3:
                continue
            parts = [x.strip() for x in ln.split("|")]
            num = parts[0].rstrip(".)").strip()
            if num.isdigit():
                idx = int(num) - 1
                if 0 <= idx < len(out) and out[idx] is None and parts[1] and parts[2] and parts[3]:
                    out[idx] = (parts[1], parts[2], parts[3])
        return out
