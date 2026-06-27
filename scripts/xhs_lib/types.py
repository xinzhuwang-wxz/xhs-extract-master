"""
types.py - 数据类型定义

集中定义 XHS extraction 用到的 dict 类型，
方便 IDE 提示和类型检查。
"""
from typing import Any, Dict, List, Optional, TypedDict


class NoteDict(TypedDict, total=False):
    """单条笔记完整数据"""
    noteId: str
    type: str
    title: str
    desc: str
    time: int
    lastUpdateTime: int
    user: Dict[str, Any]      # userId / nickname / avatar / xsecToken
    imageList: List[Dict[str, Any]]  # 含 urlDefault / urlPre / infoList
    tagList: List[Dict[str, Any]]    # 含 id / name / type
    interactInfo: Dict[str, Any]      # likedCount / commentCount / shareCount / collectedCount
    shareInfo: Dict[str, Any]
    atUserList: List[Any]
    xsecToken: str


class UserProfileDict(TypedDict, total=False):
    """用户主页完整数据"""
    userPageData: Dict[str, Any]      # basicInfo / interactions / tags / extraInfo / tabPublic
    notes: List[List[Dict[str, Any]]]  # 5 tab × N 笔记
    collect: List[Any]
    activeTab: Dict[str, Any]
    isFetchingNotes: bool


class FlatNoteDict(TypedDict, total=False):
    """扁平化的笔记数据（适合 CSV/JSONL 输出）"""
    noteId: str
    title: str
    desc: str
    type: str
    time: int
    lastUpdateTime: int
    authorUserId: str
    authorNickname: str
    authorAvatar: str
    imageCount: int
    coverUrl: str
    coverUrlDefault: str
    coverWidth: int
    coverHeight: int
    tagNames: List[str]
    tagIds: List[str]
    likedCount: str
    commentCount: str
    shareCount: str
    collectedCount: str
    imageUrls: List[str]


class FlatUserDict(TypedDict, total=False):
    """扁平化的用户数据"""
    userId: str
    nickname: str
    redId: str
    gender: int
    ipLocation: str
    desc: str
    avatar: str
    avatarBig: str
    follows: str
    fans: str
    interaction: str
    tags: List[Dict[str, str]]
    extraInfo: Dict[str, Any]
    tabPublic: Dict[str, Any]
    notesCount: int
    notes: List[Dict[str, Any]]


class AppSettingsDict(TypedDict, total=False):
    """XHS 首页 global.appSettings"""
    notificationInterval: int
    prefetchTimeout: int
    prefetchRedisExpires: int
    webLabRedisExpires: int
    searchFilterGuideConfig: Dict[str, Any]
    retryFeeds: bool
    worldCupSSRDowngrade: bool
    worldCupNightRedirectEnable: str
    grayModeConfig: Dict[str, Any]
    NIO: bool
    ICPInfoList: List[Dict[str, Any]]
    disableBanAlert: str
    showAdBlockAlert: int
    aiSearchConfig: Dict[str, Any]
    signConfig: Dict[str, Any]
    webPlayerConfig: Dict[str, Any]
    pcRelatedSearch: Dict[str, Any]
    liveFeatureSwitchConfig: Dict[str, Any]
    pcEds: str
    homefeedInitUseEdithInt: str
