#!/usr/bin/env python3
"""
xhs_zhagan.py - 榨干 INITIAL_STATE 公开白嫖天花板

穷举 5 个白嫖 URL 在 V5 工具下能拿到的所有字段，
量化每个 URL 的信息量（字段数 / 列表长度 / 关键指标）。

V4 → V5 的差异：
  - V4 时代 INITIAL_STATE 解析刚刚突破，能拿到的字段很有限
  - V5 完整展开 MobX 后，能拿到嵌套 3-4 层的所有子字段
  - V5 新增 24 个非空顶层 key 的发现

用法：
  python3 xhs_zhagan.py --url home
  python3 xhs_zhagan.py --url note --note-id XXX --xsec-token YYY
  python3 xhs_zhagan.py --url user --user-id XXX
  python3 xhs_zhagan.py --url topic --topic 美妆
  python3 xhs_zhagan.py --url categories
  python3 xhs_zhagan.py --url settings
  python3 xhs_zhagan.py --url all        # 全跑
  python3 xhs_zhagan.py --url all --output /tmp/zhagan.json
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "skills/xiaohongshu-extract/scripts"))
from xhs_public_scraper import XhsPublicScraper, _unwrap_mobx  # noqa: E402


def count_fields(obj, prefix="", max_depth=4, _depth=0):
    """递归统计 dict 字段数（含嵌套子字段）"""
    if _depth >= max_depth:
        return 0
    n = 0
    if isinstance(obj, dict):
        for k, v in obj.items():
            n += 1
            if isinstance(v, (dict, list)):
                n += count_fields(v, f"{prefix}.{k}" if prefix else k, max_depth, _depth + 1)
    elif isinstance(obj, list):
        for item in obj[:3]:  # 只展开前 3 个 list 元素
            if isinstance(item, (dict, list)):
                n += count_fields(item, prefix, max_depth, _depth + 1)
    return n


def report_note(s, note_id, xsec_token, output=None):
    """榨干单条笔记"""
    print(f"\n========= 笔记详情 {note_id} =========")
    detail = s.get_note_detail(note_id, xsec_token, "pc_feed")
    if not detail or "_error" in detail:
        print(f"  ERROR: {detail}")
        return None
    d = _unwrap_mobx(detail)
    print(f"  顶层字段: {len(d)} 个")
    print(f"  全部展开后字段数（含嵌套 3 层）: {count_fields(d)}")
    print(f"  imageList: {len(d.get('imageList', []))} 张图")
    print(f"  tagList: {len(d.get('tagList', []))} 个标签")
    print(f"  interactInfo: {json.dumps(d.get('interactInfo', {}), ensure_ascii=False)}")
    user = d.get("user", {})
    print(f"  author: {user.get('nickname')} (userId: {user.get('userId')})")
    print(f"  desc: {d.get('desc', '')[:100]}...")
    if output:
        with open(output, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=2, default=str)
    return d


def report_user(s, user_id, output=None):
    """榨干用户主页"""
    print(f"\n========= 用户主页 {user_id} =========")
    profile = s.get_user_profile(user_id)
    if not profile or "_error" in profile:
        print(f"  ERROR: {profile}")
        return None
    upd = _unwrap_mobx(profile.get("userPageData", {}))
    bi = _unwrap_mobx(upd.get("basicInfo", {}))
    notes = _unwrap_mobx(profile.get("notes", []))
    print(f"  basicInfo: {len(bi)} 字段")
    print(f"  nickname: {bi.get('nickname')}, redId: {bi.get('redId')}")
    print(f"  gender: {bi.get('gender')}, ipLocation: {bi.get('ipLocation')}")
    print(f"  desc: {bi.get('desc', '')[:80]}...")
    print(f"  interactions: {json.dumps(_unwrap_mobx(upd.get('interactions', [])), ensure_ascii=False)}")
    print(f"  tags: {json.dumps(_unwrap_mobx(upd.get('tags', [])), ensure_ascii=False)[:200]}")
    for i, tab in enumerate(notes):
        if isinstance(tab, list):
            print(f"  tab{i} 笔记数: {len(tab)}")
    if output:
        with open(output, "w", encoding="utf-8") as f:
            json.dump(profile, f, ensure_ascii=False, indent=2, default=str)
    return profile


def report_home(s, output=None):
    """榨干首页"""
    print(f"\n========= 首页 /explore =========")
    feeds = s.get_explore_feeds("pc_feed")
    print(f"  顶层字段: feeds[{len(feeds)}] + channels.categories[11] + appSettings[20]")
    print(f"  全部展开后字段数（首页 3 个 key 合计）: "
          f"{count_fields(feeds[:5]) + count_fields(s.get_explore_categories()) + count_fields(s.get_app_settings())}")
    nc = _unwrap_mobx(feeds[0]).get("noteCard", {}) if feeds else {}
    print(f"  noteCard 字段: {list(nc.keys())}")
    print(f"  示例 title: {nc.get('displayTitle')}")
    print(f"  示例 liked: {nc.get('interactInfo', {}).get('likedCount')}")
    if output:
        all_data = {
            "feeds": [_unwrap_mobx(f) for f in feeds],
            "categories": s.get_explore_categories(),
            "appSettings": s.get_app_settings(),
        }
        with open(output, "w", encoding="utf-8") as f:
            json.dump(all_data, f, ensure_ascii=False, indent=2, default=str)
    return feeds


def report_topic(s, topic_name, output=None):
    """榨干 topic 频道"""
    print(f"\n========= topic /{topic_name} =========")
    topic = s.get_topic_notes(topic_name)
    if not topic or "_error" in topic:
        print(f"  ERROR: {topic}")
        return None
    print(f"  顶层字段: {list(topic.keys())}")
    home = _unwrap_mobx(topic.get("home", {}))
    print(f"  home.filters: {len(home.get('filters', []))} 个子频道")
    print(f"  home.notes: {len(home.get('notes', []))} 条笔记 (需登录)")
    print(f"  全部展开后字段数: {count_fields(topic)}")
    if output:
        with open(output, "w", encoding="utf-8") as f:
            json.dump(topic, f, ensure_ascii=False, indent=2, default=str)
    return topic


def report_categories(s, output=None):
    """榨干首页频道分类"""
    print(f"\n========= 首页 categories =========")
    cats = s.get_explore_categories()
    print(f"  总数: {len(cats)}")
    for c in cats:
        print(f"  {c.get('id', ''):<40} | {c.get('name', '')}")
    if output:
        with open(output, "w", encoding="utf-8") as f:
            json.dump(cats, f, ensure_ascii=False, indent=2, default=str)
    return cats


def report_settings(s, output=None):
    """榨干 appSettings"""
    print(f"\n========= appSettings (首页元数据) =========")
    app = s.get_app_settings()
    print(f"  总 keys: {len(app)}")
    for k, v in app.items():
        if isinstance(v, dict):
            print(f"  {k}: dict({len(v)} keys)")
        elif isinstance(v, list):
            print(f"  {k}: list[{len(v)}]")
        else:
            print(f"  {k}: {repr(v)[:80]}")
    if output:
        with open(output, "w", encoding="utf-8") as f:
            json.dump(app, f, ensure_ascii=False, indent=2, default=str)
    return app


def run_all(s, output_dir):
    """榨干所有 5 个白嫖 URL"""
    Path(output_dir).mkdir(parents=True, exist_ok=True)

    # 1. 首页
    feeds = report_home(s, output=f"{output_dir}/1_home.json")

    # 2. 拿首页第一篇笔记的 noteId + xsecToken
    if feeds:
        f0 = _unwrap_mobx(feeds[0])
        note_id = f0.get("id")
        xsec_token = f0.get("xsecToken")
        if note_id and xsec_token:
            # 3. 笔记详情
            report_note(s, note_id, xsec_token, output=f"{output_dir}/3_note.json")
            # 4. 笔记作者主页
            detail = s.get_note_detail(note_id, xsec_token, "pc_feed")
            if detail and "_error" not in detail:
                author_id = _unwrap_mobx(detail).get("user", {}).get("userId")
                if author_id:
                    report_user(s, author_id, output=f"{output_dir}/4_user.json")
        # 5. 首页 categories
        report_categories(s, output=f"{output_dir}/5_categories.json")
        # 6. appSettings
        report_settings(s, output=f"{output_dir}/6_app_settings.json")
        # 7. topic
        report_topic(s, "美妆", output=f"{output_dir}/7_topic.json")


def main():
    parser = argparse.ArgumentParser(description="XHS 榨干白嫖天花板")
    parser.add_argument("--url", required=True,
                        choices=["home", "note", "user", "topic", "categories", "settings", "all"],
                        help="要榨干的 URL 类型")
    parser.add_argument("--note-id", help="笔记 ID (--url note 时必填)")
    parser.add_argument("--xsec-token", help="笔记 xsecToken (--url note 时必填)")
    parser.add_argument("--user-id", help="用户 ID (--url user 时必填)")
    parser.add_argument("--topic", help="topic 名 (--url topic 时必填)")
    parser.add_argument("--output", help="输出 JSON 路径")
    args = parser.parse_args()

    s = XhsPublicScraper()

    if args.url == "home":
        report_home(s, args.output)
    elif args.url == "note":
        if not args.note_id or not args.xsec_token:
            print("ERROR: --url note 需要 --note-id 和 --xsec-token")
            sys.exit(1)
        report_note(s, args.note_id, args.xsec_token, args.output)
    elif args.url == "user":
        if not args.user_id:
            print("ERROR: --url user 需要 --user-id")
            sys.exit(1)
        report_user(s, args.user_id, args.output)
    elif args.url == "topic":
        topic_name = args.topic or "美妆"
        report_topic(s, topic_name, args.output)
    elif args.url == "categories":
        report_categories(s, args.output)
    elif args.url == "settings":
        report_settings(s, args.output)
    elif args.url == "all":
        output_dir = args.output or "/tmp/xhs_zhagan"
        run_all(s, output_dir)


if __name__ == "__main__":
    main()
