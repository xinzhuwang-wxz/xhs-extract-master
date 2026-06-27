"""
redfox_client - 红狐数据 API 薄封装

按 skill 最佳实践：纯 stdlib + requests。

红狐数据 (redfox.hk) 是国内直连的新媒体数据 API，覆盖：
  小红书 / 抖音 / 公众号 / 视频号 / 快手 / 微博 / 今日头条

XHS 端点（v6.1.0 实测）：
  - queryAccountDetail: POST /story/api/xhsUser/queryAccountDetail
  - queryWorkDetail:    POST /story/api/xhsUser/queryWorkDetail
  - searchArticle:      POST /story/api/xhsUser/searchArticle
  - searchUser:         POST /story/api/xhsUser/searchUser (待接入)

auth 方式：REDFOX_API_KEY 或 X-API-KEY header（不是 Bearer！）
定价：最低 ¥0.02/次
"""
import requests
from .api_keys import get_api_key

BASE_URL = "https://redfox.hk"
TIMEOUT = 15


def _check_available() -> tuple[bool, str | None]:
    key = get_api_key("redfox")
    if not key:
        return False, "REDFOX_API_KEY not set"
    return True, key


def _call(method: str, path: str, **kwargs) -> tuple[bool, dict]:
    """统一红狐 API 调用

    Args:
        method: "GET" or "POST"
        path: 例如 "/story/api/xhsUser/queryWorkDetail"
        **kwargs:
            - json_body (dict): POST body
            - params (dict): GET query params (rare)
    """
    ok, key = _check_available()
    if not ok:
        return False, {"error": key}

    url = f"{BASE_URL}{path}"
    headers = kwargs.pop("headers", {})
    headers["REDFOX_API_KEY"] = key
    headers["Content-Type"] = "application/json"

    try:
        json_body = kwargs.pop("json_body", None)
        if method.upper() == "GET":
            r = requests.get(url, headers=headers, params=kwargs, timeout=TIMEOUT)
        else:
            r = requests.post(url, headers=headers, json=json_body, **kwargs, timeout=TIMEOUT)
        r.raise_for_status()
        data = r.json()
        # 红狐 code=2000 表示成功
        if data.get("code") != 2000:
            return False, {"error": f"redfox api: {data.get('msg', 'unknown')}", "raw": data}
        return True, data
    except requests.RequestException as e:
        return False, {"error": f"network: {e}"}
    except ValueError as e:
        return False, {"error": f"json parse: {e}"}


# ========== XHS endpoint ==========

def query_work_detail(work_id: str = None, work_link: str = None) -> tuple[bool, dict]:
    """获取小红书作品内容详情

    Args:
        work_id: 作品id，如 "6a03be1b0000000035033163"
        work_link: 作品链接，如 "https://www.xiaohongshu.com/explore/6a2ac3020000000035022d8e"

    Returns:
        (ok, data) — data 字段: workTitle, workDesc, workLikedCount, workCommentsCount,
        workCollectedCount, workReadedCount, workSharedCount, coverUrl, workUrl,
        accountNickname, accountUserid, workType
    """
    body = {}
    if work_id:
        body["workId"] = work_id
    if work_link:
        body["workLink"] = work_link
    if not body:
        return False, {"error": "workId or workLink required"}
    ok, resp = _call("POST", "/story/api/xhsUser/queryWorkDetail", json_body=body)
    if ok:
        return True, resp.get("data") or {}
    return False, resp


def query_account_detail(account_id: str, user_id: str = None) -> tuple[bool, dict]:
    """获取小红书账号信息

    Args:
        account_id: 账号平台展示id，如 "6712113999"
        user_id: 账号主键id，如 "6357c096000000001802aa80"

    Returns:
        (ok, data) — data 字段: accountName, accountAvatar, accountFans, accountLikes,
        accountTotalWorks, accountFollows, ipLocation, province, city, gender, accountDesc
    """
    body = {"accountId": account_id}
    if user_id:
        body["userId"] = user_id
    ok, resp = _call("POST", "/story/api/xhsUser/queryAccountDetail", json_body=body)
    if ok:
        return True, resp.get("data") or {}
    return False, resp


def search_article(keyword: str, offset: int = 0, sort_type: str = "default") -> tuple[bool, dict]:
    """搜索关键词获取小红书作品

    Args:
        keyword: 搜索关键词
        offset: 分页偏移
        sort_type: 排序方式，默认 "default"

    Returns:
        (ok, data) — data 字段: total, hasMore, list[workId, workTitle, workDesc,
        coverUrl, workUrl, workLikedCount, workCommentsCount, workCollectedCount,
        workReadedCount, workSharedCount, accountNickname, accountUserid, workType]
    """
    body = {"keyword": keyword, "offset": offset, "sortType": sort_type}
    ok, resp = _call("POST", "/story/api/xhsUser/searchArticle", json_body=body)
    if ok:
        return True, resp.get("data") or {}
    return False, resp


# ========== 高层封装（对接 atom enrichment）==========

def enrich_note(note_id: str, note: dict, flat: dict) -> dict:
    """通过红狐 enrich 笔记详情

    note_id 是 24hex note_id，红狐用 workLink 模式查询。
    """
    if not _check_available()[0]:
        return {"available": False, "status": "skipped"}

    # 拼 workLink
    work_link = f"https://www.xiaohongshu.com/explore/{note_id}"
    ok, data = query_work_detail(work_link=work_link)

    if not ok or not data:
        return {"available": True, "status": "no_data", "error": data.get("error")}

    return {
        "available": True,
        "source": "redfox.hk/queryWorkDetail",
        "real_engagement": {
            "liked_count": data.get("workLikedCount"),
            "comments_count": data.get("workCommentsCount"),
            "collected_count": data.get("workCollectedCount"),
            "shared_count": data.get("workSharedCount"),
            "read_count": data.get("workReadedCount"),
        },
        "title": data.get("workTitle"),
        "desc": data.get("workDesc"),
        "cover_url": data.get("coverUrl"),
        "author": {
            "nickname": data.get("accountNickname"),
            "user_id": data.get("accountUserid"),
        },
        "work_type": data.get("workType"),
        "raw": data,
    }


def enrich_user(user_id: str, flat: dict) -> dict:
    """通过红狐 enrich 用户信息

    从 flat 中提取 redId 作为 accountId，调用红狐 queryAccountDetail。
    如果 flat 中没有 redId，则 fallback 到 searchUser 用昵称搜索。

    Returns:
        {
            "available": bool,
            "source": "redfox.hk/queryAccountDetail",
            "account_fans": int | None,
            "account_likes": int | None,
            "account_total_works": int | None,
            "account_follows": int | None,
            "account_collectes": int | None,
            "ip_location": str | None,
            "gender": int | None,
            "account_desc": str | None,
            "raw": dict | None,
            "error": str | None,
        }
    """
    if not _check_available()[0]:
        return {"available": False, "status": "skipped"}

    # 从 flat 中提取 redId 作为 accountId
    red_id = None
    nickname = None
    if isinstance(flat, dict):
        bi = flat.get("userPageData", {}).get("basicInfo", {}) or {}
        red_id = bi.get("redId", "")
        nickname = bi.get("nickname", "")

    if not red_id:
        return {"available": True, "status": "skipped", "note": "flat 中无 redId，无法映射红狐 accountId"}

    # 优先用 redId 调 queryAccountDetail
    ok, data = query_account_detail(account_id=red_id, user_id=user_id)

    if not ok or not data:
        return {"available": True, "status": "error", "error": data.get("error", "unknown") if isinstance(data, dict) else str(data)}

    return {
        "available": True,
        "source": "redfox.hk/queryAccountDetail",
        "account_fans": data.get("accountFans"),
        "account_likes": data.get("accountLikes"),
        "account_total_works": data.get("accountTotalWorks"),
        "account_follows": data.get("accountFollows"),
        "account_collectes": data.get("accountCollectes"),
        "ip_location": data.get("ipLocation"),
        "province": data.get("province"),
        "city": data.get("city"),
        "gender": data.get("gender"),
        "account_desc": data.get("accountDesc"),
        "account_name": data.get("accountName"),
        "account_avatar": data.get("accountAvatar"),
        "raw": data,
    }


def enrich_search(keyword: str, page: int = 1) -> dict:
    """通过红狐 enrich 搜索结果

    红狐 searchArticle 返回 keyword→结果列表。
    offset = (page-1) * 20
    """
    if not _check_available()[0]:
        return {"available": False, "status": "skipped"}

    offset = (page - 1) * 20
    ok, data = search_article(keyword, offset=offset)

    if not ok or not data:
        return {"available": True, "status": "error", "error": data.get("error")}

    items = []
    for item in data.get("list", []):
        items.append({
            "work_id": item.get("workId"),
            "title": item.get("workTitle"),
            "desc": item.get("workDesc"),
            "cover_url": item.get("coverUrl"),
            "url": item.get("workUrl"),
            "liked_count": item.get("workLikedCount"),
            "comments_count": item.get("workCommentsCount"),
            "collected_count": item.get("workCollectedCount"),
            "shared_count": item.get("workSharedCount"),
            "read_count": item.get("workReadedCount"),
            "author_nickname": item.get("accountNickname"),
            "author_user_id": item.get("accountUserid"),
            "work_type": item.get("workType"),
        })

    return {
        "available": True,
        "source": "redfox.hk/searchArticle",
        "total": data.get("total"),
        "has_more": data.get("hasMore"),
        "items": items,
        "next_page": page + 1 if data.get("hasMore") else None,
    }


def enrich_topic(page_id: str, sort: str = "trend", cursor: str = None, has_more: bool = None) -> dict:
    """红狐无 topic 接口，返回 skipped"""
    return {"available": True, "status": "skipped", "note": "红狐无 topic feed 接口"}