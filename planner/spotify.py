"""Now-playing + controls for the Spotify desktop app, via AppleScript.

No API keys or sign-in needed: it talks to the Spotify app running on this Mac.
macOS asks once to allow python3 to control Spotify — click OK.
"""
import base64
import json
import os
import re
import subprocess
import time
import urllib.parse
import urllib.request

from . import storage

SEP = "|~|"
KEYS_FILE = os.path.join(storage.DATA_DIR, "spotify_api.json")
_token = {"value": None, "expires": 0}

SCRIPT_NOW = f'''
if application "Spotify" is running then
  tell application "Spotify"
    set playerSt to (player state as text)
    try
      set t to current track
      return playerSt & "{SEP}" & (name of t) & "{SEP}" & (artist of t) & "{SEP}" & (album of t) & "{SEP}" & (artwork url of t) & "{SEP}" & (player position as text) & "{SEP}" & (duration of t as text) & "{SEP}" & (spotify url of t)
    on error
      return playerSt
    end try
  end tell
else
  return "closed"
end if
'''

COMMANDS = {
    "playpause": "playpause",
    "play": "play",
    "pause": "pause",
    "next": "next track",
    "previous": "previous track",
}


def _osa(script, timeout=5):
    out = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=timeout)
    if out.returncode != 0:
        raise RuntimeError(out.stderr.strip() or "osascript failed")
    return out.stdout.strip()


def now_playing():
    try:
        raw = _osa(SCRIPT_NOW)
    except Exception as e:
        return {"state": "error", "error": str(e)}
    parts = raw.split(SEP)
    if len(parts) < 8:
        return {"state": parts[0] or "closed"}
    state, title, artist, album, art, pos, dur, uri = parts[:8]
    track_id = uri.split(":")[-1] if uri.startswith("spotify:track:") else ""
    try:
        position, duration = float(pos), int(float(dur)) / 1000
    except ValueError:
        position, duration = 0.0, 0.0
    return {
        "state": state, "title": title, "artist": artist, "album": album, "art": art,
        "position": position, "duration": duration,
        "url": f"https://open.spotify.com/track/{track_id}" if track_id else "",
    }


def command(cmd):
    if cmd == "open":
        subprocess.Popen(["open", "-a", "Spotify"])
        return True
    if cmd not in COMMANDS:
        raise ValueError("unknown command")
    _osa(f'tell application "Spotify" to {COMMANDS[cmd]}')
    return True


# ---------- "play something": typed or spoken requests ----------

def keys():
    try:
        with open(KEYS_FILE) as f:
            d = json.load(f)
        return d if d.get("client_id") and d.get("client_secret") else None
    except (OSError, ValueError):
        return None


def save_keys(client_id, client_secret):
    os.makedirs(storage.DATA_DIR, exist_ok=True)
    with open(KEYS_FILE, "w") as f:
        json.dump({"client_id": client_id.strip(), "client_secret": client_secret.strip()}, f)
    _token["value"], _token["expires"] = None, 0


def _api_token():
    if _token["value"] and time.time() < _token["expires"] - 30:
        return _token["value"]
    k = keys()
    if not k:
        return None
    auth = base64.b64encode(f"{k['client_id']}:{k['client_secret']}".encode()).decode()
    req = urllib.request.Request("https://accounts.spotify.com/api/token", data=b"grant_type=client_credentials",
                                 headers={"Authorization": f"Basic {auth}", "Content-Type": "application/x-www-form-urlencoded"})
    with urllib.request.urlopen(req, timeout=8) as r:
        d = json.load(r)
    _token["value"], _token["expires"] = d["access_token"], time.time() + d.get("expires_in", 3600)
    return _token["value"]


# ---------- your Spotify account (one-time login) ----------
# Spotify only shows *your* playlists, and the songs inside any playlist, to a logged-in user.
USER_FILE = os.path.join(storage.DATA_DIR, "spotify_user.json")
REDIRECT = "http://127.0.0.1:5151/"          # must also be listed in the app's Redirect URIs on developer.spotify.com
SCOPES = "playlist-read-private playlist-read-collaborative"
_login = {"state": None}


def _user():
    try:
        with open(USER_FILE) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _save_user(d):
    os.makedirs(storage.DATA_DIR, exist_ok=True)
    fd = os.open(USER_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(d, f)


def login_url():
    import secrets
    k = keys()
    if not k:
        return None
    _login["state"] = secrets.token_urlsafe(16)
    return "https://accounts.spotify.com/authorize?" + urllib.parse.urlencode({
        "client_id": k["client_id"], "response_type": "code", "redirect_uri": REDIRECT,
        "scope": SCOPES, "state": _login["state"], "show_dialog": "false"})


def is_login_callback(state):
    return bool(state) and state == _login["state"]


def _token_request(form):
    k = keys()
    auth = base64.b64encode(f"{k['client_id']}:{k['client_secret']}".encode()).decode()
    req = urllib.request.Request("https://accounts.spotify.com/api/token", data=urllib.parse.urlencode(form).encode(),
                                 headers={"Authorization": f"Basic {auth}", "Content-Type": "application/x-www-form-urlencoded"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.load(r)


def finish_login(code, state):
    if not is_login_callback(state):
        raise ValueError("login link expired, try Connect again")
    _login["state"] = None
    d = _token_request({"grant_type": "authorization_code", "code": code, "redirect_uri": REDIRECT})
    u = {"access": d["access_token"], "refresh": d.get("refresh_token"), "expires": time.time() + d.get("expires_in", 3600)}
    _save_user(u)
    try:
        me = _user_get("me")
        u["name"], u["id"] = me.get("display_name") or me.get("id"), me.get("id")
        _save_user(u)
    except Exception:
        pass
    return u


def _user_token():
    u = _user()
    if not u or not keys():
        return None
    if time.time() < u.get("expires", 0) - 60:
        return u["access"]
    if not u.get("refresh"):
        return None
    d = _token_request({"grant_type": "refresh_token", "refresh_token": u["refresh"]})
    u["access"], u["expires"] = d["access_token"], time.time() + d.get("expires_in", 3600)
    if d.get("refresh_token"):
        u["refresh"] = d["refresh_token"]
    _save_user(u)
    return u["access"]


def _user_get(path):
    tok = _user_token()
    if not tok:
        raise PermissionError("not connected")
    url = path if path.startswith("http") else "https://api.spotify.com/v1/" + path
    with urllib.request.urlopen(urllib.request.Request(url, headers={"Authorization": f"Bearer {tok}"}), timeout=10) as r:
        return json.load(r)


def account():
    u = _user()
    return {"connected": bool(u and u.get("refresh")), "name": (u or {}).get("name") or ""}


def disconnect():
    try:
        os.remove(USER_FILE)
    except OSError:
        pass


def my_playlists():
    out, url = [], "me/playlists?limit=50"
    while url and len(out) < 1000:
        d = _user_get(url)
        out += [p for p in d.get("items", []) if p]
        url = d.get("next")
    return out


def _pl_norm(name):
    return re.sub(r"[\s\W_]+", " ", (name or "").lower()).strip()


def find_my_playlist(name):
    """Your own (or followed) playlist by name: exact, then starts-with, then close spelling."""
    want = _pl_norm(name)
    if not want:
        return None
    pls = my_playlists()
    for test in (lambda n: n == want, lambda n: n.replace(" ", "") == want.replace(" ", ""),
                 lambda n: n.startswith(want), lambda n: want in n):
        hit = next((p for p in pls if test(_pl_norm(p["name"]))), None)
        if hit:
            return hit
    scored = sorted(((_similar(want, _pl_norm(p["name"])), p) for p in pls), key=lambda x: -x[0])
    return scored[0][1] if scored and scored[0][0] >= 0.8 else None


def playlist_tracks(pid):
    out = []
    for first in (f"playlists/{pid}/items?limit=50", f"playlists/{pid}/tracks?limit=50"):
        try:
            url = first
            while url and len(out) < 2000:
                d = _user_get(url)
                for e in d.get("items", []):
                    t = (e or {}).get("item") or (e or {}).get("track")
                    if not t or t.get("is_local") or not t.get("uri"):
                        continue
                    out.append({"uri": t["uri"], "name": t.get("name", ""),
                                "by": ", ".join(a["name"] for a in t.get("artists", []) if a.get("name"))})
                url = d.get("next")
            return out
        except urllib.error.HTTPError as e:
            if e.code not in (403, 404) or out:
                raise
    return out


def search(q, kind="track", title=None):
    """First Spotify result for q. kind: track | album | playlist | artist. Needs API keys."""
    tok = _api_token()
    if not tok:
        return None
    url = "https://api.spotify.com/v1/search?" + urllib.parse.urlencode({"q": q, "type": kind, "limit": 8})
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {tok}"})
    with urllib.request.urlopen(req, timeout=8) as r:
        d = json.load(r)
    items = [i for i in d.get(kind + "s", {}).get("items", []) if i]
    if not items:
        return None
    # prefer a result whose title IS what was asked for (ignoring "(Live)", " - 旧版", 起風了 vs 起风了 …)
    want = _norm_title(title or q)
    same = lambda name: _norm_title(name) == want or _same_chinese(_norm_title(name), want)   # 愛人錯過 == 爱人错过
    it = next((i for i in items if want and same(i["name"])), None) \
        or next((i for i in items if want and _norm_title(i["name"]).startswith(want)), None) \
        or items[0]
    by = ", ".join(a["name"] for a in it.get("artists", [])) if kind != "playlist" else (it.get("owner") or {}).get("display_name", "")
    exact = bool(want) and (_norm_title(it["name"]).startswith(want) or same(it["name"]))
    return {"uri": it["uri"], "name": it["name"], "by": by, "kind": kind, "exact": exact}


def _same_chinese(a, b):
    """Traditional vs simplified spelling of the same Chinese title (same characters' pinyin)."""
    if not (a and b and len(a) == len(b) and _CJK.search(a) and _CJK.search(b)):
        return False
    try:
        from pypinyin import lazy_pinyin
        return lazy_pinyin(a) == lazy_pinyin(b)
    except Exception:
        return False


def _norm_title(name):
    name = re.sub(r"\s*[\(（\[【].*?[\)）\]】]", "", name or "")      # drop (Live) / （電視劇…）
    name = re.split(r"\s+[-–—]\s+", name)[0]                       # drop " - 旧版" / " - Remastered"
    return re.sub(r"[\s'’\"“”.,!?·]", "", name.translate(_T2S_TITLE)).lower()


# ---------- pinyin: "qi feng le by zhou shen" -> Zhou Shen's 起風了 ----------

def _search_items(q, kind="track", offset=0):
    tok = _api_token()
    if not tok:
        return []
    url = "https://api.spotify.com/v1/search?" + urllib.parse.urlencode({"q": q, "type": kind, "limit": 10, "offset": offset})
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {tok}"})
    try:
        with urllib.request.urlopen(req, timeout=8) as r:
            return [i for i in json.load(r).get(kind + "s", {}).get("items", []) if i]
    except Exception:
        return []


def _letters(s):
    return re.sub(r"[^a-z]", "", (s or "").lower())


def _py(name):
    """Toneless pinyin letters of a (Chinese or mixed) title/name: '起風了 (Live)' -> 'qifengle'."""
    try:
        from pypinyin import lazy_pinyin
    except ImportError:
        return _letters(name)
    base = re.sub(r"\s*[\(（\[【].*?[\)）\]】]", "", name or "")
    base = re.split(r"\s+[-–—]\s+", base)[0]
    return _letters("".join(lazy_pinyin(base)))


def looks_pinyin(text):
    words = re.findall(r"[a-zA-Z]+", text or "")
    if not words or re.search(r"[^a-zA-Z\s'’-]", text or ""):
        return False
    try:
        from Pinyin2Hanzi import is_pinyin
    except ImportError:
        return False
    return all(is_pinyin(w.lower()) for w in words)


def _hanzi_guesses(text, n=3):
    """'qi feng le' -> ['起风了', '奇峰了', …] (best guesses)."""
    try:
        from Pinyin2Hanzi import DefaultDagParams, dag, simplify_pinyin
        sylls = [simplify_pinyin(w) for w in re.findall(r"[a-zA-Z]+", text.lower())]
        return ["".join(r.path) for r in dag(DefaultDagParams(), sylls, path_num=n)]
    except Exception:
        return []


def _similar(a, b):
    import difflib
    return 1.0 if a == b else difflib.SequenceMatcher(None, a, b).ratio()


def _artist_ok(by, artist):
    """Does a result's artist string ('Zhou Shen, 郭沁') match what was asked ('zhou shen', '周深', 'Joe Shen'…)?"""
    if not artist:
        return True
    want = _letters(artist)
    for part in re.split(r"\s*[,&、/]\s*", by or ""):
        if artist.strip().lower() in part.lower() or part.lower() in artist.strip().lower() and part.strip():
            return True
        if want and max(_similar(want, _letters(part)), _similar(want, _py(part))) >= 0.75:
            return True
    return False


_REMIX = re.compile(r"remix|version|mix|\bdj\b|伴奏|instrumental|cover|翻唱|karaoke|speed|slowed|reverb|抖音|0\.8|1\.\d", re.I)


def _pinyin_find(title, artist=None, kind="track"):
    """Find a song from a pinyin (or mis-heard) title, optionally by a pinyin/romanised artist name."""
    from concurrent.futures import ThreadPoolExecutor
    want = _letters(title)
    if not want:
        return None
    guesses = _hanzi_guesses(title) if looks_pinyin(title) else []
    tracks, artist_names = {}, []          # uri -> (track, best rank seen)

    def collect(queries):
        with ThreadPoolExecutor(max_workers=8) as ex:
            for items in ex.map(lambda qo: _search_items(qo[0], offset=qo[1]), queries):
                for rank, t in enumerate(items):
                    if t["uri"] not in tracks or rank < tracks[t["uri"]][1]:
                        tracks[t["uri"]] = (t, rank)

    def pick():
        best, best_score = None, 0.0
        for t, rank in tracks.values():
            score = _similar(want, _py(t["name"]))
            by = ", ".join(a["name"] for a in t.get("artists", []))
            if artist:
                score += 0.15 if (any(a["name"] in artist_names for a in t.get("artists", [])) or _artist_ok(by, artist)) else -0.25
            if re.search(r"[\u3400-\u9fff]", t["name"]):
                score += 0.05                                   # the Chinese original over romanised re-uploads
            if _REMIX.search(t["name"]):
                score -= 0.12
            score -= rank * 0.004                               # Spotify's own relevance order as a tie-break
            if score > best_score:
                best, best_score = t, score
        return best, best_score

    if artist:
        want_artist = _letters(artist)
        with ThreadPoolExecutor(max_workers=4) as ex:
            lists = list(ex.map(lambda q: _search_items(q, "artist"),
                                [artist] + (_hanzi_guesses(artist, 2) if looks_pinyin(artist) else [])))
        cands = [a for lst in lists for a in lst[:3]]
        sim = lambda a: max(_similar(want_artist, _letters(a["name"])), _similar(want_artist, _py(a["name"])))
        for a in sorted(cands, key=lambda a: -sim(a)):
            if sim(a) >= 0.6 and a["name"] not in artist_names and len(artist_names) < 2:
                artist_names.append(a["name"])
        q = [(f'{g} artist:"{n}"', 0) for n in artist_names for g in guesses] + [(f'{g} {n}', 0) for n in artist_names[:1] for g in guesses[:2]]
        q += [(g, 0) for g in guesses[:2]]
        collect(q)
        best, score = pick()
        if score < 0.95 and artist_names:                       # not found yet: page through the artist's songs
            collect([(f'artist:"{n}"', off) for n in artist_names for off in (0, 10, 20, 30, 40)])
    else:
        collect([(g, 0) for g in guesses])
    best, score = pick()
    if not best or score < 0.72:
        return None
    return {"uri": best["uri"], "name": best["name"], "by": ", ".join(a["name"] for a in best.get("artists", [])),
            "kind": "track", "exact": True, "score": score}


# popular Chinese-language singers & bands, so a pinyin / slightly mis-heard name still lands ("gao wu shen" -> 告五人)
ZH_ARTISTS = """周杰伦 林俊杰 周深 告五人 五月天 陈奕迅 邓紫棋 薛之谦 毛不易 李荣浩 王菲 蔡依林 张学友 孙燕姿 田馥甄 梁静茹
刘若英 莫文蔚 华晨宇 汪苏泷 许嵩 王力宏 陶喆 方大同 草东没有派对 落日飞车 苏打绿 吴青峰 八三夭 伍佰 张惠妹 萧敬腾 杨丞琳
韦礼安 卢广仲 李宗盛 罗大佑 周华健 任贤齐 张韶涵 郭静 徐佳莹 艾怡良 魏如萱 宇宙人 理想混蛋 椅子乐团 茄子蛋 万能青年旅店
新裤子 痛仰 逃跑计划 海龟先生 房东的猫 陈粒 赵雷 宋冬野 朴树 李健 张震岳 邓丽君 王心凌 光良 品冠 曹格 林宥嘉 杨宗纬
张杰 张碧晨 周笔畅 李宇春 张靓颖 胡彦斌 林忆莲 张信哲 容祖儿 杨千嬅 古巨基 谢霆锋 Beyond 黄家驹 买辣椒也用券 程响 王贰浪
队长 颜人中 单依纯 王嘉尔 鹿晗 蔡徐坤 易烊千玺 王俊凯 王源 时代少年团 那英 刀郎 张艺兴 黄霄云 周兴哲 郁可唯 刘宇宁 毛阿敏
陈楚生 汪峰 许巍 郑钧 窦唯 张国荣 梅艳芳 刘德华 黎明 郭富城 陈慧娴 叶倩文 林子祥 王杰 齐秦 费玉清 蔡琴 齐豫 潘玮柏 罗志祥
飞儿乐团 S.H.E 信乐团 动力火车 F.I.R. 蓝心湄 戴佩妮 范玮琪 萧亚轩 王若琳 柯有伦 庾澄庆 李玟 蔡健雅 孙盛希 吴汶芳 白安
JJ Lin 周深 摩登兄弟刘宇宁 井胧 银临 河图 双笙 等什么君 李玉刚 金志文 隔壁老樊 海来阿木 en 小阿七 王靖雯 张远 苏醒 檀健次
陈卓璇 张韶涵 袁娅维 任然 傅梦彤 王赫野 承桓 艾辰 张妙格 柏松 孟慧圆 告五人 deca joins 康士坦的变化球 傻子与白痴 庄心妍""".split()


def _artist_guess(q):
    """Best artist for a spoken/typed name: {'uri','name','score'} or None."""
    from concurrent.futures import ThreadPoolExecutor
    want = _letters(q) if not _CJK.search(q) else _py(q)
    if not want or len(want) < 3:
        return None
    sim = lambda name: max(_similar(want, _letters(name)), _similar(want, _py(name)))
    curated = [(sc, n) for sc, n in sorted(((sim(n), n) for n in set(ZH_ARTISTS)), reverse=True)[:2] if sc >= 0.75]
    queries = [(x, 0.0) for x in [q] + (_hanzi_guesses(q, 2) if looks_pinyin(q) else [])] + [(n, sc) for sc, n in curated]
    with ThreadPoolExecutor(max_workers=6) as ex:
        lists = list(ex.map(lambda x: _search_items(x[0], "artist"), queries))
    best, best_score = None, 0.0
    for (query, curated_sim), lst in zip(queries, lists):
        for rank, a in enumerate(lst[:4]):
            sc = sim(a["name"]) + (0.05 if a["name"] in ZH_ARTISTS else 0)
            if curated_sim and rank == 0:
                # 周杰伦 -> Spotify says "Jay Chou", 五月天 -> "Mayday": trust the list's match for its top result
                sc = max(sc, curated_sim + 0.05)
            if sc > best_score:
                best, best_score = a, sc
    if not best:
        return None
    return {"uri": best["uri"], "name": best["name"], "by": "", "kind": "artist", "exact": best_score >= 0.8, "score": best_score}


def play_uri(uri):
    _osa(f'tell application "Spotify"\nactivate\nplay track "{uri}"\nend tell', timeout=8)


def _ensure_open():
    if _osa('application "Spotify" is running') != "true":
        subprocess.run(["open", "-a", "Spotify"])
        time.sleep(3)


_FILLER = re.compile(r"^(hey|ok|okay|hi|yo|please|can you|could you|spotify|planner|vincent planner|pikachu|,|\s)+", re.I)
_KIND = re.compile(r"^(?:the\s+)?(?:(album|playlist|artist|song|track|some|something by)\s+)?(.+?)$", re.I)
_CJK = re.compile(r"[㐀-鿿豈-﫿]")
# Chinese filler: wake words, greetings, politeness, trailing particles
_ZH_FILLER = re.compile(r"^(?:嘿|喂|哎|你好|您好|hey|ok|okay|spotify|planner|pikachu|皮卡丘|皮卡|请|麻烦|麻烦你|帮我|给我|能不能|可以|可不可以|你能|你可以|[\s,，。.!！?？、:：])+", re.I)
_ZH_TAIL = re.compile(r"(?:一下|吧|呗|啊|呀|嘛|好吗|好不好|可以吗|谢谢|[\s,，。.!！?？、])+$")
_ZH_NUM = {"零": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10, "百": 100}

MSG = {
    "empty": ("say something like \"play Lover by Taylor Swift\"", "试试说「播放周杰伦的晴天」"),
    "pause": ("paused", "已暂停"), "play": ("playing", "继续播放"),
    "next": ("skipped", "下一首"), "previous": ("going back", "上一首"),
    "volume": ("volume {v}%", "音量 {v}%"),
    "shuffle_on": ("shuffle on", "随机播放已开启"), "shuffle_off": ("shuffle off", "随机播放已关闭"),
    "now": ("{title} by {artist}", "正在播放：{artist} 的《{title}》"), "nothing": ("nothing is playing", "现在没有在播放"),
    "playing": ("playing {what}", "正在播放 {what}"),
    "notfound": ("couldn't find \"{q}\" on Spotify", "Spotify 上找不到「{q}」"),
    "searchfail": ("search failed: {e}", "搜索失败：{e}"),
    "queued": ("added {what} to the queue (#{n})", "已加入队列：{what}（第 {n} 首）"),
    "queue_empty": ("the queue is empty", "队列是空的"),
    "queue_list": ("up next: {list}", "接下来：{list}"),
    "queue_cleared": ("cleared the queue", "已清空队列"),
    "queue_full": ("the queue is full (500 songs)", "队列已满（500 首）"),
    "pl_queued": ("added {n} songs from \"{name}\" to the queue", "已把歌单《{name}》的 {n} 首歌加入队列"),
    "pl_queued_play": ("playing \"{name}\": {first} now, {n} more queued", "播放歌单《{name}》：先放《{first}》，后面 {n} 首已排队"),
    "pl_connect": ("to queue a playlist, connect your Spotify account first (⚙ → Connect)", "要把歌单加入队列，先连接你的 Spotify 账号（⚙ → 连接）"),
    "pl_notfound": ("couldn't find a playlist called \"{q}\" in your library", "你的歌单里没有「{q}」"),
    "pl_empty": ("\"{name}\" has no songs I can play", "歌单《{name}》里没有能播放的歌"),
    "queue_nokeys": ("queueing needs the Spotify API keys (⚙)", "加入队列需要 Spotify API 密钥（⚙）"),
    "opened": ("opened Spotify search for \"{q}\" · tap the top result (add API keys for one-shot play)",
               "已在 Spotify 搜索「{q}」· 点第一个结果（加上 API 密钥就能直接播放）"),
}


def _say(key, zh, **kw):
    return MSG[key][1 if zh else 0].format(**kw)


def _zh_int(txt):
    """'50' / '五十' / '八十五' / '一百' -> int."""
    if txt.isdigit():
        return int(txt)
    total, cur = 0, 0
    for ch in txt:
        n = _ZH_NUM.get(ch)
        if n is None:
            return None
        if n in (10, 100):
            total += (cur or 1) * n; cur = 0
        else:
            cur = n
    return total + cur


def _volume(delta=None, absolute=None, zh=False):
    cur = int(float(_osa('tell application "Spotify" to sound volume') or 50))
    v = max(0, min(100, absolute if absolute is not None else cur + delta))
    _osa(f'tell application "Spotify" to set sound volume to {v}')
    return {"ok": True, "say": _say("volume", zh, v=v)}


def _simple(action, zh):
    script = {"pause": "pause", "play": "play", "next": "next track", "previous": "previous track",
              "shuffle_on": "set shuffling to true", "shuffle_off": "set shuffling to false"}[action]
    _osa(f'tell application "Spotify" to {script}')
    return {"ok": True, "say": _say(action, zh)}


def _now(zh):
    n = now_playing()
    if not n.get("title"):
        return {"ok": True, "say": _say("nothing", zh)}
    return {"ok": True, "say": _say("now", zh, title=n["title"], artist=n["artist"])}


def _find_and_play(q, kind, zh, title=None, artist=None, queue=False):
    """title/artist: when known, search precisely (track:… artist:…). queue=True adds it to the up-next list."""
    if queue:
        kind = "track"                                   # only songs can be queued (an album never "ends" cleanly)
        if not keys():
            return {"ok": False, "say": _say("queue_nokeys", zh)}
    if title and artist and kind in ("track", "album"):
        q = f"{kind}:{title} artist:{artist}"
    plain = re.sub(r"\b(track|album|artist):", "", q).strip()
    if kind == "playlist" and not queue and keys() and account()["connected"]:
        try:
            pl = find_my_playlist(plain)                     # your own "let down" before a stranger's
        except Exception:
            pl = None
        if pl:
            play_uri(pl["uri"])
            return {"ok": True, "say": _say("playing", zh, what=(f"歌单《{pl['name']}》" if zh else f"your playlist \"{pl['name']}\"")), "uri": pl["uri"]}
    if keys():
        try:
            hit = search(q, kind, title=title or plain)
            if title and artist and (not hit or not hit["exact"]):   # precise search missed the title: try plain words
                alt = search(plain, kind, title=title)
                if alt and (alt["exact"] or not hit):
                    hit = alt
            if title and artist and (not hit or not hit["exact"]) and not looks_pinyin(title):   # that artist doesn't have it: the right song beats a random one
                alt = search(title, kind, title=title)
                if alt and alt["exact"]:
                    hit = alt
            if hit and artist and not _artist_ok(hit["by"], artist):
                hit["exact"] = False                                 # right title, wrong singer
            ptitle = title or plain
            if kind == "track" and (looks_pinyin(ptitle) or (artist and (not hit or not hit["exact"]))):
                alt = _pinyin_find(ptitle, artist)                   # "qi feng le by zhou shen"
                if alt:
                    hit = alt
            if kind == "track" and not artist and not title and not queue:
                # a bare name might be a singer or band: "play gao wu ren" / "播放告五人" / "play taylor swift"
                exact_song = hit and hit["exact"] and not looks_pinyin(plain) and "score" not in hit
                if not exact_song:
                    ag = _artist_guess(plain)
                    song_score = hit.get("score", 0.9 if hit and hit["exact"] else 0) if hit else 0
                    if ag and ag["score"] >= 0.8 and (ag["score"] > song_score + 0.02 or song_score < 0.85):
                        hit, kind = ag, "artist"
        except Exception as e:  # bad keys, no internet…
            return {"ok": False, "say": _say("searchfail", zh, e=str(e)[:120])}
        if not hit:
            return {"ok": False, "say": _say("notfound", zh, q=plain)}
        if queue:
            return _enqueue(hit, zh)
        play_uri(hit["uri"])
        if kind == "track":
            queue_state["current"] = hit["uri"]
        if zh:
            what = (hit["name"] if kind == "artist" else
                    f"{hit['by']} 的《{hit['name']}》" if hit["by"] and kind != "playlist" else f"歌单《{hit['name']}》" if kind == "playlist" else f"《{hit['name']}》")
        else:
            what = hit["name"] + (f" by {hit['by']}" if hit["by"] else "")
        return {"ok": True, "say": _say("playing", zh, what=what), "uri": hit["uri"]}
    # no API keys: open the search inside the Spotify app so it's one tap away
    _osa(f'tell application "Spotify"\nactivate\nopen location "spotify:search:{urllib.parse.quote(plain)}"\nend tell')
    return {"ok": True, "say": _say("opened", zh, q=plain), "opened_search": True}


# ---------- up-next queue ----------
# Spotify's own queue needs a Premium user login, so the planner keeps its own list:
# a watcher starts the next queued song the moment the current one ends, and "next" jumps to it.
import threading  # noqa: E402

QUEUE_MAX = 500
queue_state = {"items": [], "current": None}
_qlock = threading.Lock()
_watch = {"thread": None}

SCRIPT_TICK = f'''
if application "Spotify" is running then
  tell application "Spotify"
    try
      return (player state as text) & "{SEP}" & (player position as text) & "{SEP}" & (duration of current track as text) & "{SEP}" & (spotify url of current track)
    on error
      return (player state as text)
    end try
  end tell
else
  return "closed"
end if
'''


def get_queue():
    with _qlock:
        return [dict(i) for i in queue_state["items"]]


def remove_from_queue(index):
    with _qlock:
        if 0 <= index < len(queue_state["items"]):
            queue_state["items"].pop(index)
            return True
    return False


def clear_queue():
    with _qlock:
        n = len(queue_state["items"])
        queue_state["items"].clear()
    return n


def play_next_in_queue():
    """Start the first queued song. Returns the item, or None if the queue is empty."""
    with _qlock:
        item = queue_state["items"].pop(0) if queue_state["items"] else None
    if item:
        play_uri(item["uri"])
        queue_state["current"] = item["uri"]
    return item


def _tick():
    try:
        parts = _osa(SCRIPT_TICK, timeout=4).split(SEP)
    except Exception:
        return None
    if len(parts) < 4:
        return {"state": parts[0]}
    try:
        return {"state": parts[0], "pos": float(parts[1]), "dur": float(parts[2]) / 1000, "uri": parts[3]}
    except ValueError:
        return {"state": parts[0]}


def _watch_loop():
    last = None
    while True:
        if not queue_state["items"]:
            last = None
            time.sleep(1.5)
            continue
        t = _tick()
        if not t or "uri" not in t:
            last = None
            time.sleep(2)
            continue
        left = t["dur"] - t["pos"]
        if t["state"] == "playing" and 0 < t["dur"] and left <= 1.3:
            time.sleep(max(0.0, left - 0.45))              # hand over right at the end of the song
            play_next_in_queue()
            last = None
            time.sleep(2)
            continue
        if last and t["uri"] != last["uri"] and last["state"] == "playing" and last["dur"] - last["pos"] < 4:
            play_next_in_queue()                           # missed the very end: Spotify moved on by itself
            last = None
            time.sleep(2)
            continue
        if t["state"] == "stopped" and last and last["state"] == "playing":
            play_next_in_queue()
            last = None
            time.sleep(2)
            continue
        last = t
        time.sleep(1.0 if left > 6 else 0.3)


def start_queue_watcher():
    if _watch["thread"] and _watch["thread"].is_alive():
        return
    _watch["thread"] = threading.Thread(target=_watch_loop, daemon=True)
    _watch["thread"].start()


def _find_and_queue(q, zh, title=None, artist=None, kind="track"):
    if kind == "playlist":
        return _queue_playlist(q, zh)
    return _find_and_play(q, "track", zh, title=title, artist=artist, queue=True)


def _queue_playlist(q, zh):
    """'queue let down (playlist)': every song of your playlist, in order, onto the up-next list."""
    if not keys() or not account()["connected"]:
        return {"ok": False, "say": _say("pl_connect", zh), "need_login": True}
    try:
        pl = find_my_playlist(q)
        if not pl:
            return {"ok": False, "say": _say("pl_notfound", zh, q=q)}
        tracks = playlist_tracks(pl["id"])
    except Exception as e:
        return {"ok": False, "say": _say("searchfail", zh, e=str(e)[:120])}
    name = pl["name"]
    if not tracks:
        return {"ok": False, "say": _say("pl_empty", zh, name=name)}
    for t in tracks:
        t["from"] = name
    now = _tick() or {}
    play_first = now.get("state") != "playing" and not queue_state["items"]
    first = tracks.pop(0) if play_first else None
    with _qlock:
        room = QUEUE_MAX - len(queue_state["items"])
        added = tracks[:max(0, room)]
        queue_state["items"].extend(added)
    if first:
        play_uri(first["uri"])
        queue_state["current"] = first["uri"]
    start_queue_watcher()
    if first:
        return {"ok": True, "say": _say("pl_queued_play", zh, name=name, first=first["name"], n=len(added)), "queued": True}
    if not added:
        return {"ok": False, "say": _say("queue_full", zh)}
    return {"ok": True, "say": _say("pl_queued", zh, name=name, n=len(added)), "queued": True}


_PL_SUFFIX = re.compile(r"\s*[(\[（【]?\s*(?:playlist|歌单|播放列表)\s*[)\]）】]?\s*$", re.I)
_PL_PREFIX = re.compile(r"^\s*(?:(?:my|the)\s+)?(?:playlist|歌单|播放列表)\s*[:：]?\s*", re.I)


def _split_kind(text):
    """'let down (playlist)' / 'playlist let down' / 'my let down playlist' / '歌单 学习' -> ("playlist", "let down")."""
    t = text.strip()
    if _PL_SUFFIX.search(t) and _PL_SUFFIX.sub("", t).strip():
        return "playlist", re.sub(r"^(?:my|the)\s+", "", _PL_SUFFIX.sub("", t).strip(), flags=re.I).strip("《》\"' ")
    if _PL_PREFIX.match(t) and _PL_PREFIX.sub("", t).strip():
        return "playlist", _PL_PREFIX.sub("", t).strip("《》\"' ")
    return "track", t


def _enqueue(hit, zh):
    item = {"uri": hit["uri"], "name": hit["name"], "by": hit.get("by") or ""}
    what = (f"{item['by']} 的《{item['name']}》" if item["by"] else f"《{item['name']}》") if zh else \
        item["name"] + (f" by {item['by']}" if item["by"] else "")
    now = _tick() or {}
    if now.get("state") != "playing" and not queue_state["items"]:
        play_uri(item["uri"])                              # nothing on: just play it
        queue_state["current"] = item["uri"]
        return {"ok": True, "say": _say("playing", zh, what=what), "uri": item["uri"]}
    with _qlock:
        if len(queue_state["items"]) >= QUEUE_MAX:
            return {"ok": False, "say": _say("queue_full", zh)}
        queue_state["items"].append(item)
        n = len(queue_state["items"])
    start_queue_watcher()
    return {"ok": True, "say": _say("queued", zh, what=what, n=n), "uri": item["uri"], "queued": True}


def _queue_list(zh):
    items = get_queue()
    if not items:
        return {"ok": True, "say": _say("queue_empty", zh)}
    names = "，".join if zh else ", ".join
    shown = names([f"{i+1}. {it['name']}" for i, it in enumerate(items[:5])])
    more = (f" …+{len(items) - 5}" if len(items) > 5 else "")
    return {"ok": True, "say": _say("queue_list", zh, list=shown + more)}


def _skip(zh):
    item = play_next_in_queue()
    if item:
        what = (f"{item['by']} 的《{item['name']}》" if item["by"] else f"《{item['name']}》") if zh else \
            item["name"] + (f" by {item['by']}" if item["by"] else "")
        return {"ok": True, "say": _say("playing", zh, what=what)}
    return _simple("next", zh)


_T2S_TITLE = str.maketrans("風雲傷愛說們會這個來對時後過還裡夢聲點開關單專輯隨機聽樂歡難遠飛橋燈淚憶戀華淺見長東車紅綠藍將問題親寶貝們變讓請麼誰嗎為無與從頭邊幾種號",
                           "风云伤爱说们会这个来对时后过还里梦声点开关单专辑随机听乐欢难远飞桥灯泪忆恋华浅见长东车红绿蓝将问题亲宝贝们变让请么谁吗为无与从头边几种号")

# traditional -> simplified for the command words, so 暫停 / 聲音大一點 / 播放歌單 work too (one char for one char)
_T2S = str.maketrans("暫聲點隨機單專輯開關調繼續個換聽來給幫麼誰這樂輕響靜設為過們邊幾讓請麻煩選擇從頭遍歡亂順條聽",
                     "暂声点随机单专辑开关调继续个换听来给帮么谁这乐轻响静设为过们边几让请麻烦选择从头遍欢乱顺条听")


def _ask_zh(t):
    """Chinese requests: 暂停 / 下一首 / 大声点 / 音量五十 / 播放周杰伦的晴天 / 来点林俊杰的歌 / 播放歌单 学习 …"""
    t = _ZH_TAIL.sub("", _ZH_FILLER.sub("", t.translate(_T2S))).strip()
    if not t:
        return {"ok": False, "say": _say("empty", True)}
    _ensure_open()
    if re.fullmatch(r"(?:暂停|停|停止|停下|停一下|别放了|不要放了|安静|静音|关掉音乐|关了|pause)(?:播放|音乐|歌)?", t):
        return _simple("pause", True)
    if re.fullmatch(r"(?:继续|继续播放|接着放|接着播|播放|开始播放|放歌|放音乐|恢复播放|play|resume)", t, re.I):
        return _simple("play", True)
    if re.fullmatch(r"(?:下一首|下一个|下首|跳过|切歌|换一首|换首歌|换歌|下一曲|跳过这首|不喜欢这首)(?:歌)?", t):
        return _skip(True)
    if re.fullmatch(r"(?:清空|清除|删掉|取消)(?:播放)?(?:队列|列表|排队)|(?:clear|empty) (?:the )?queue", t, re.I):
        clear_queue()
        return {"ok": True, "say": _say("queue_cleared", True)}
    if re.fullmatch(r"(?:播放)?(?:队列|排队)(?:里)?(?:有什么|有哪些|是什么)?(?:歌)?|接下来(?:放|播)?(?:什么|哪首)(?:歌)?|下一首是什么", t):
        return _queue_list(True)
    m = (re.fullmatch(r"(?:把|将)?\s*(.+?)\s*(?:加入|加到|添加到|放进|放到|排进)(?:播放)?(?:队列|排队|列表)(?:里|中)?", t)
         or re.fullmatch(r"(?:加入|添加|排队|加)(?:播放)?(?:队列|排队)?[:：]?\s*(.+)", t)
         or re.fullmatch(r"(?:下一首|接下来|等一下|待会儿?|之后)(?:放|播放|播|听)\s*(.+)", t)
         or re.fullmatch(r"(?:queue(?: up)?|add)\s+(.+?)(?:\s+to (?:the )?queue)?", t, re.I))
    if m:
        rest = m.group(1).strip()
        kind, plq = _split_kind(rest)
        if kind == "playlist":
            return _queue_playlist(plq, True)
        mm = re.fullmatch(r"(.+?)\s*(?:的|唱的)\s*《?(.+?)》?", rest)
        if mm and not re.search(r"\bby\b", rest):
            return _find_and_queue(f"{mm.group(2)} {mm.group(1)}", True, title=mm.group(2), artist=mm.group(1))
        mm = re.fullmatch(r"《(.+?)》\s*(.*)", rest)
        if mm:
            return _find_and_queue(f"{mm.group(1)} {mm.group(2)}".strip(), True, title=mm.group(1), artist=mm.group(2).strip() or None)
        mm = re.fullmatch(r"(.+?)\s+by\s+(.+)", rest, re.I)
        if mm:
            return _find_and_queue(rest, True, title=mm.group(1), artist=mm.group(2))
        return _find_and_queue(rest, True)
    if re.fullmatch(r"(?:上一首|上一个|上首|上一曲|回到上一首|返回|再放一遍|重放|重新播放)(?:歌)?", t):
        return _simple("previous", True)
    m = re.fullmatch(r"(?:把)?(?:音量|声音)(?:调到|调成|设为|设成|设置为|设置成|到|为|是)?\s*([0-9]{1,3}|[零一二两三四五六七八九十百]+)\s*(?:%|％|百分比)?", t)
    if m and _zh_int(m.group(1)) is not None:
        return _volume(absolute=_zh_int(m.group(1)), zh=True)
    if re.search(r"(?:大声|大点声|大一点|调大|开大|加大|响一点|响点|放大声)", t):
        return _volume(delta=15, zh=True)
    if re.search(r"(?:小声|小点声|小一点|调小|关小|减小|轻一点|轻点|太吵)", t):
        return _volume(delta=-15, zh=True)
    if re.fullmatch(r"(?:关闭|关掉|取消|不要)随机(?:播放)?|顺序播放", t):
        return _simple("shuffle_off", True)
    if re.fullmatch(r"(?:打开|开启|开)?随机(?:播放)?|乱序播放", t):
        return _simple("shuffle_on", True)
    if re.search(r"(?:什么歌|哪首歌|歌名|谁唱的|谁的歌|在放什么|在播什么|这是什么|这首歌叫什么)", t):
        return _now(True)

    # play something
    rest = re.sub(r"^(?:(?:play|put on|listen to|i want to hear)(?![a-z])\s*)?(?:我想听|我要听|想听|要听|播放|播|放一首|放一下|放首|放点|放|来一首|来首|来点|来|听一下|听听|听|搜索|搜一下|找一下|找)?\s*", "", t, flags=re.I).strip()
    if not rest:
        return _simple("play", True)
    m = re.fullmatch(r"(?:歌单|播放列表)\s*(.+?)(?:的?歌单)?", rest) or re.fullmatch(r"(.+?)\s*(?:歌单|播放列表)", rest)
    if m:
        return _find_and_play(m.group(1).strip(), "playlist", True)
    m = re.fullmatch(r"(.+?)\s*的?专辑\s*《?(.+?)》?", rest)           # 周杰伦的专辑范特西
    if m:
        return _find_and_play(f"{m.group(2)} {m.group(1)}", "album", True, title=m.group(2), artist=m.group(1))
    m = re.fullmatch(r"专辑\s*《?(.+?)》?", rest)
    if m:
        return _find_and_play(m.group(1), "album", True)
    m = re.fullmatch(r"(.+?)\s*(?:的|唱的)?(?:歌|歌曲|音乐|的歌吧)", rest)  # 来点周杰伦的歌
    if m and not re.search(r"《", rest):
        return _find_and_play(m.group(1).strip(), "artist", True)
    m = re.fullmatch(r"(.+?)\s*(?:的|唱的)\s*《?(.+?)》?", rest)       # 周杰伦的晴天 / 林俊杰唱的江南
    if m:
        return _find_and_play(f"{m.group(2)} {m.group(1)}", "track", True, title=m.group(2), artist=m.group(1))
    m = re.fullmatch(r"《(.+?)》\s*(.*)", rest)                           # 《晴天》周杰伦
    if m:
        return _find_and_play(f"{m.group(1)} {m.group(2)}".strip(), "track", True,
                              title=m.group(1), artist=m.group(2).strip() or None)
    by = re.fullmatch(r"(.+?)\s+by\s+(.+)", rest, re.I)                  # mixed: 播放 lover by taylor swift
    if by:
        return _find_and_play(rest, "track", True, title=by.group(1), artist=by.group(2))
    return _find_and_play(rest, "track", True)


_WAKE_SPLIT = re.compile(r"(?:(?:hey|hi|ok|okay|yo|嘿|喂|你好)[\s,，]*)?(?<![a-z])(?:spotify|vincent planner|planner|pikachu|皮卡丘|皮卡)(?![a-z])", re.I)


def clean_request(text):
    """Voice can stack repeats ('play起风了play起风了', 'spotify play X spotify play X'): keep one, the latest."""
    parts = [p.strip(" \t,，。.!！?？、") for p in _WAKE_SPLIT.split(text or "")]
    parts = [p for p in parts if p]
    t = parts[-1] if parts else ""
    t = re.sub(r"\s+", " ", t)
    m = re.fullmatch(r"(.+?)(?:[\s,，。.]*\1)+", t, re.S)          # exact repeat → once
    if m:
        t = m.group(1)
    # repeated command verb: 'play X play X' / 'play X 播放 X' → the last one
    verbs = list(re.finditer(r"(?:(?<![a-z])(?:play|put on|listen to)(?![a-z])|播放|我想听|我要听|来一首|放一首)", t, re.I))
    if len(verbs) > 1:
        t = t[verbs[-1].start():]
    return t.strip()


def ask(text):
    """Understand a request, English or Chinese: 'play lover by taylor swift' / 'pause' / '播放周杰伦的晴天' / '下一首'."""
    raw = clean_request(text)
    if _CJK.search(raw):
        return _ask_zh(raw)
    t = _FILLER.sub("", raw.lower()).strip(" .!?")
    if not t:
        return {"ok": False, "say": _say("empty", False)}
    _ensure_open()
    if re.fullmatch(r"(pause|stop|shh|shush|quiet|be quiet|mute)", t):
        return _simple("pause", False)
    if re.fullmatch(r"(play|resume|continue|unpause|go|keep going)", t):
        return _simple("play", False)
    if re.fullmatch(r"(next|skip|skip it|next song|next track|skip this)", t):
        return _skip(False)
    if re.fullmatch(r"(?:clear|empty|reset) (?:the |my )?queue|(?:clear|empty) up next", t):
        clear_queue()
        return {"ok": True, "say": _say("queue_cleared", False)}
    if re.fullmatch(r"(?:what(?:'s| is) (?:in |on )?(?:the |my )?queue|(?:show|list) (?:the |my )?queue|queue|what(?:'s| is) (?:up )?next)", t):
        return _queue_list(False)
    m = (re.fullmatch(r"(?:add|put)\s+(.+?)\s+(?:to|in|on|into)\s+(?:the |my )?(?:queue|up next)", t)
         or re.fullmatch(r"(?:queue(?: up)?|enqueue|add to (?:the )?queue|up next)\s+(.+)", t)
         or re.fullmatch(r"play\s+(.+?[^,])\s+(?:next|after this(?: one| song)?)", t))
    if m:
        kind, q = _split_kind(m.group(1))
        if kind == "playlist":
            return _queue_playlist(q, False)
        q = _KIND.fullmatch(q).group(2).strip()
        by = re.fullmatch(r"(.+?)\s+by\s+(.+)", q)
        if by:
            return _find_and_queue(q, False, title=by.group(1), artist=by.group(2))
        return _find_and_queue(q, False)
    if re.fullmatch(r"(previous|back|go back|last song|previous song|previous track|again|replay)", t):
        return _simple("previous", False)
    m = re.fullmatch(r"(?:turn it |volume )?(up|louder|down|quieter|softer)|(?:set )?volume (?:to )?(\d{1,3})(?:\s*%)?", t)
    if m:
        if m.group(2):
            return _volume(absolute=int(m.group(2)))
        return _volume(delta=15 if m.group(1) in ("up", "louder") else -15)
    if re.fullmatch(r"shuffle(?: on)?", t):
        return _simple("shuffle_on", False)
    if re.fullmatch(r"shuffle off|no shuffle|unshuffle", t):
        return _simple("shuffle_off", False)
    if re.fullmatch(r"(what(?:'s| is) (?:this|playing)|what song is this|who is this)", t):
        return _now(False)
    m = re.fullmatch(r"(?:play|put on|start|i want to hear|listen to)\s+(.+)", t) or re.fullmatch(r"(.+)", t)
    pk, pq = _split_kind(m.group(1))
    if pk == "playlist":
        return _find_and_play(pq, "playlist", False)
    k = _KIND.fullmatch(m.group(1).strip())
    kind_word, q = (k.group(1) or "").strip(), k.group(2).strip()
    kind = {"album": "album", "playlist": "playlist", "artist": "artist", "some": "artist", "something by": "artist"}.get(kind_word, "track")
    by = re.fullmatch(r"(.+?)\s+by\s+(.+)", q)
    if kind in ("track", "album") and by:
        return _find_and_play(q, kind, False, title=by.group(1), artist=by.group(2))
    return _find_and_play(q, kind, False)
