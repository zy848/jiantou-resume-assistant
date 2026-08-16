from __future__ import annotations

import math
import re
from collections import Counter
from typing import Any, Dict, Iterable, List, Tuple


ALIASES: Dict[str, List[str]] = {
    "full_name": ["full name", "legal name", "applicant name", "candidate name", "name of applicant", "姓名", "真实姓名", "中文名", "候选人姓名", "申请人姓名"],
    "first_name": ["first name", "given name", "forename", "名"],
    "last_name": ["last name", "family name", "surname", "姓"],
    "preferred_name": ["preferred name", "nickname", "常用名", "昵称"],
    "email": ["email", "email address", "e-mail", "mail address", "contact email", "email id", "邮箱", "电子邮箱", "电子邮件", "邮件地址", "常用邮箱", "联系邮箱"],
    "phone": ["phone", "phone number", "mobile", "mobile number", "cell phone", "telephone", "contact number", "手机号", "手机号码", "移动电话", "移动号码", "联络电话", "联系电话", "电话号码", "电话"],
    "wechat": ["wechat", "weixin", "wechat id", "wechat account", "微信", "微信号", "微信ID", "微信账号", "个人微信"],
    "location": ["location", "current location", "current residence", "residence", "city", "address", "所在地", "现居地", "现居城市", "居住地", "所在城市", "城市", "地址"],
    "linkedin": ["linkedin", "linkedin profile", "linkedin url"],
    "github": ["github", "github profile", "github url"],
    "portfolio": ["portfolio", "portfolio url", "作品集", "作品集链接"],
    "website": ["personal website", "website", "homepage", "个人网站", "主页"],
    "summary": ["professional summary", "profile summary", "resume summary", "career summary", "职业概述", "职业摘要", "个人总结", "核心概述"],
    "self_evaluation": ["self evaluation", "self assessment", "personal statement", "personal profile", "about you", "about me", "bio", "自我评价", "个人评价", "个人陈述", "个人概述", "自我总结", "个人优势", "自我介绍", "个人简介", "关于我"],
    "skills": ["skills", "technical skills", "key skills", "competencies", "areas of expertise", "expertise", "capabilities", "tech stack", "技能", "专业技能", "专业特长", "个人技能", "技术能力", "技术栈", "能力标签", "核心技能", "核心能力", "特长"],
    "languages": ["languages", "language skills", "language proficiency", "语言能力", "外语水平", "语言技能"],
    "certifications": ["certifications", "certificates", "professional credentials", "资格证书", "资质认证", "专业认证", "证书"],
    "links": ["profile links", "social links", "other links", "个人链接", "社交链接", "其他链接"],
    "current_company": ["current company", "current employer", "most recent company", "现公司", "当前公司", "当前雇主", "最近公司", "公司名称", "company"],
    "current_title": ["current title", "current position", "job title", "position title", "现职位", "当前职位", "职位名称", "岗位名称", "title"],
    "experience": ["work experience", "experience description", "employment history", "responsibilities", "工作经历", "经历描述", "工作内容", "职责描述"],
    "school": ["school", "school name", "university", "college", "institution", "institution name", "education provider", "学校", "学校名称", "院校", "院校名称", "就读院校", "毕业院校", "教育机构", "培养单位"],
    "degree": ["degree", "degree type", "education level", "academic qualification", "qualification", "学历", "最高学历", "学历层次", "学位", "学位类型"],
    "major": ["major", "field of study", "study field", "program", "concentration", "discipline", "专业", "专业名称", "所学专业", "学科方向", "主修"],
    "gpa": ["gpa", "cumulative gpa", "grade point average", "weighted average", "academic score", "学业成绩", "平均成绩", "加权平均分", "平均学分绩", "平均绩点", "绩点"],
    "education_start": ["education start date", "school start date", "enrollment date", "入学时间", "就读开始时间", "教育开始时间", "起始学年"],
    "education_end": ["graduation date", "education end date", "school end date", "completion date", "毕业时间", "预计毕业时间", "就读结束时间", "教育结束时间"],
    "education_rank": ["class rank", "academic rank", "cohort rank", "成绩排名", "专业排名", "班级排名", "年级排名", "排名"],
    "education_research": ["research", "research output", "research results", "publications", "papers and patents", "academic achievements", "研究成果", "科研成果", "科研产出", "学术成果", "论文专利", "发表论文", "发表成果"],
    "education_coursework": ["coursework", "relevant courses", "core courses", "主修课程", "相关课程", "核心课程", "课程"],
    "education_honors": ["education honors", "academic honors", "scholarships", "奖学金", "在校荣誉", "校内荣誉", "教育荣誉"],
    "education_description": ["education description", "education details", "campus experience", "教育描述", "教育经历描述", "在校经历", "学习情况"],
    "internship_company": ["internship company", "internship employer", "internship organization", "实习公司", "实习单位", "实践单位", "实习经历公司", "实习公司名称"],
    "internship_title": ["internship title", "internship position", "intern role", "实习岗位", "实习职位", "实习角色", "实践岗位", "实习经历职位"],
    "internship_start": ["internship start", "实习开始时间", "实习起始时间"],
    "internship_end": ["internship end", "实习结束时间", "实习截止时间"],
    "internships": ["internship experience", "internship description", "practical experience", "实习经历", "实习经验", "实习实践", "实践经历", "实习内容", "实习描述"],
    "project_name": ["project name", "initiative name", "项目名称", "课题名称"],
    "project_role": ["project role", "role in project", "项目角色", "项目职责"],
    "project_start": ["project start", "项目开始时间", "项目起始时间"],
    "project_end": ["project end", "项目结束时间", "项目截止时间"],
    "projects": ["project experience", "project description", "selected projects", "academic projects", "项目经历", "项目经验", "项目实践", "代表项目", "科研项目", "课程项目", "项目描述", "项目内容"],
    "competition_name": ["competition name", "contest name", "award name", "比赛名称", "竞赛名称", "奖项名称", "荣誉名称", "获奖项目"],
    "competition_role": ["competition role", "contest role", "参赛角色", "竞赛角色", "比赛职责"],
    "competition_award": ["competition award", "contest award", "award", "honor", "prize", "比赛奖项", "竞赛奖项", "所获奖项", "获奖等级", "荣誉等级", "获奖情况"],
    "competition_level": ["competition level", "比赛级别", "竞赛级别"],
    "competition_organizer": ["competition organizer", "contest organizer", "主办单位", "赛事主办方", "组织机构"],
    "competition_date": ["competition date", "比赛时间", "竞赛时间", "获奖时间"],
    "competitions": ["competition experience", "contest experience", "honors and awards", "awards and achievements", "比赛经历", "竞赛经历", "竞赛获奖", "荣誉奖项", "获奖经历", "获奖情况"],
    "additional_information": ["additional information", "other information", "supplementary information", "miscellaneous", "补充信息", "附加信息", "其他信息", "更多信息", "其他经历"],
    "target_role": ["desired role", "position applied", "target role", "job applied for", "意向岗位", "申请职位", "目标岗位"],
    "salary": ["expected salary", "salary expectation", "desired salary", "期望薪资", "薪资期望"],
    "availability": ["availability", "available start date", "notice period", "到岗时间", "可入职时间", "离职周期"],
    "work_authorization": ["work authorization", "authorized to work", "right to work", "工作许可", "工作授权"],
    "requires_sponsorship": ["require sponsorship", "need sponsorship", "visa sponsorship", "签证担保", "需要担保"],
    "willing_to_relocate": ["willing to relocate", "relocation", "接受调动", "愿意搬迁", "异地工作"],
}

REVIEW_KEYS = {"salary", "availability", "work_authorization", "requires_sponsorship", "willing_to_relocate"}


def normalize(value: Any) -> str:
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "", str(value or "").lower())


def split_name(full_name: str) -> Tuple[str, str]:
    name = full_name.strip()
    if not name:
        return "", ""
    if re.fullmatch(r"[\u4e00-\u9fff]{2,4}", name):
        return name[1:], name[0]
    parts = name.split()
    if len(parts) == 1:
        return parts[0], ""
    return parts[0], parts[-1]


def profile_values(profile: Dict[str, Any]) -> Dict[str, str]:
    basics = profile.get("basics", {}) if isinstance(profile.get("basics"), dict) else {}
    target = profile.get("target", {}) if isinstance(profile.get("target"), dict) else {}
    first_name, last_name = split_name(str(basics.get("full_name", "")))
    values: Dict[str, str] = {
        "full_name": str(basics.get("full_name", "")),
        "first_name": first_name,
        "last_name": last_name,
        "preferred_name": str(basics.get("preferred_name", "")),
        "email": str(basics.get("email", "")),
        "phone": str(basics.get("phone", "")),
        "wechat": str(basics.get("wechat", "")),
        "location": str(basics.get("location", "")),
        "linkedin": str(basics.get("linkedin", "")),
        "github": str(basics.get("github", "")),
        "portfolio": str(basics.get("portfolio", "")),
        "website": str(basics.get("website", "")),
        "summary": str(profile.get("summary", "")),
        "self_evaluation": str(profile.get("self_evaluation", "")),
        "skills": ", ".join(str(value) for value in profile.get("skills", []) if value),
        "languages": ", ".join(
            " · ".join(str(value.get(key, "")) for key in ("name", "proficiency") if value.get(key))
            for value in profile.get("languages", []) if isinstance(value, dict)
        ),
        "certifications": ", ".join(str(value) for value in profile.get("certifications", []) if value),
        "links": "\n".join(str(value) for value in profile.get("links", []) if value),
        "target_role": str(target.get("role", "")),
        "salary": str(target.get("salary", "")),
        "availability": str(target.get("availability", "")),
        "work_authorization": str(target.get("work_authorization", "")),
        "requires_sponsorship": str(target.get("requires_sponsorship", "")),
        "willing_to_relocate": str(target.get("willing_to_relocate", "")),
    }

    experience = profile.get("experience", [])
    if isinstance(experience, list) and experience:
        current = experience[0] if isinstance(experience[0], dict) else {}
        values["current_company"] = str(current.get("company", ""))
        values["current_title"] = str(current.get("title", ""))
        sections = []
        for item in experience:
            if not isinstance(item, dict):
                continue
            heading = " · ".join(x for x in [str(item.get("company", "")), str(item.get("title", ""))] if x)
            highlights = "\n".join(f"• {x}" for x in item.get("highlights", []) if x)
            sections.append("\n".join(x for x in [heading, highlights] if x))
        values["experience"] = "\n\n".join(x for x in sections if x)

    internships = profile.get("internships", [])
    if isinstance(internships, list) and internships:
        latest = internships[0] if isinstance(internships[0], dict) else {}
        values["internship_company"] = str(latest.get("company", ""))
        values["internship_title"] = str(latest.get("title", ""))
        values["internship_start"] = str(latest.get("start_date", ""))
        values["internship_end"] = str(latest.get("end_date", ""))
        values["internships"] = _format_experiences(internships)
        if not values.get("current_company"):
            values["current_company"] = values["internship_company"]
            values["current_title"] = values["internship_title"]

    education = profile.get("education", [])
    if isinstance(education, list) and education:
        latest = education[0] if isinstance(education[0], dict) else {}
        values.update(
            {
                "school": str(latest.get("school", "")),
                "degree": str(latest.get("degree", "")),
                "major": str(latest.get("major", "")),
                "gpa": str(latest.get("gpa", "")),
                "education_start": str(latest.get("start_date", "")),
                "education_end": str(latest.get("end_date", "")),
                "education_rank": str(latest.get("rank", "")),
                "education_research": "\n".join(str(value) for value in latest.get("research_results", []) if value),
                "education_coursework": "\n".join(str(value) for value in latest.get("coursework", []) if value),
                "education_honors": "\n".join(str(value) for value in latest.get("honors", []) if value),
                "education_description": str(latest.get("description", "")),
            }
        )
    projects = profile.get("projects", [])
    if isinstance(projects, list) and projects:
        latest = projects[0] if isinstance(projects[0], dict) else {}
        values["project_name"] = str(latest.get("name", ""))
        values["project_role"] = str(latest.get("role", ""))
        values["project_start"] = str(latest.get("start_date", ""))
        values["project_end"] = str(latest.get("end_date", ""))
        values["projects"] = _format_named_items(projects, "name")
    competitions = profile.get("competitions", [])
    if isinstance(competitions, list) and competitions:
        latest = competitions[0] if isinstance(competitions[0], dict) else {}
        values["competition_name"] = str(latest.get("name", ""))
        values["competition_role"] = str(latest.get("role", ""))
        values["competition_award"] = str(latest.get("award", ""))
        values["competition_level"] = str(latest.get("level", ""))
        values["competition_organizer"] = str(latest.get("organizer", ""))
        values["competition_date"] = str(latest.get("date", ""))
        values["competitions"] = _format_named_items(competitions, "name")
    other = profile.get("other_sections", [])
    if isinstance(other, list):
        values["additional_information"] = "\n\n".join(
            "\n".join(part for part in [str(item.get("title", "")), str(item.get("content", ""))] if part)
            for item in other if isinstance(item, dict)
        )
    return values


def _format_experiences(items: Iterable[Dict[str, Any]]) -> str:
    sections = []
    for item in items:
        if not isinstance(item, dict):
            continue
        heading = " · ".join(str(item.get(key, "")) for key in ("company", "title") if item.get(key))
        dates = " - ".join(str(item.get(key, "")) for key in ("start_date", "end_date") if item.get(key))
        bullets = "\n".join(f"• {value}" for value in item.get("highlights", []) if value)
        sections.append("\n".join(value for value in (heading, dates, bullets) if value))
    return "\n\n".join(value for value in sections if value)


def _format_named_items(items: Iterable[Dict[str, Any]], name_key: str) -> str:
    sections = []
    for item in items:
        if not isinstance(item, dict):
            continue
        heading = " · ".join(str(item.get(key, "")) for key in (name_key, "role", "award") if item.get(key))
        description = str(item.get("description", ""))
        bullets = "\n".join(f"• {value}" for value in item.get("highlights", []) if value)
        sections.append("\n".join(value for value in (heading, description, bullets) if value))
    return "\n\n".join(value for value in sections if value)


def field_text(field: Dict[str, Any]) -> str:
    return " ".join(
        str(field.get(key, "")) for key in ("label", "name", "id", "placeholder", "autocomplete", "inputmode", "aria_description", "section", "context")
    ).strip()


def field_score(field: Dict[str, Any], key: str, aliases: Iterable[str]) -> float:
    primary_text = " ".join(
        str(field.get(name, ""))
        for name in ("label", "name", "id", "placeholder", "autocomplete", "inputmode", "aria_description")
    )
    context_text = " ".join(str(field.get(name, "")) for name in ("section", "context"))
    score = max(alias_score(primary_text, aliases), alias_score(context_text, aliases) * 0.72)
    compact = normalize(primary_text)
    section = normalize(context_text)
    field_type = normalize(field.get("type"))
    autocomplete = normalize(field.get("autocomplete"))
    inputmode = normalize(field.get("inputmode"))
    if field_type == "email" or autocomplete == "email" or inputmode == "email":
        return 1.0 if key == "email" else min(score, 0.35)
    if field_type == "tel" or autocomplete.startswith("tel") or inputmode == "tel":
        return 1.0 if key == "phone" else min(score, 0.35)
    autocomplete_map = {"name": "full_name", "givenname": "first_name", "familyname": "last_name"}
    if autocomplete_map.get(autocomplete) == key:
        return 1.0
    section_rules = {
        "school": (("教育", "学历", "院校", "education", "academic"), ("学校", "院校", "机构", "单位", "school", "university", "college", "institution", "provider")),
        "degree": (("教育", "学历", "education", "academic"), ("学历", "学位", "层次", "degree", "qualification", "level")),
        "major": (("教育", "学历", "education", "academic"), ("专业", "学科", "方向", "主修", "major", "program", "discipline", "field")),
        "gpa": (("教育", "学历", "education", "academic"), ("绩点", "成绩", "平均分", "gpa", "grade", "score")),
        "education_start": (("教育", "学历", "education", "academic"), ("开始", "入学", "起始", "start", "enroll")),
        "education_end": (("教育", "学历", "education", "academic"), ("结束", "毕业", "完成", "end", "graduat", "completion")),
        "education_rank": (("教育", "学历", "education", "academic"), ("排名", "名次", "rank")),
        "education_research": (("教育", "科研", "学术", "education", "academic", "research"), ("科研", "研究", "论文", "专利", "成果", "research", "publication", "paper", "patent", "output")),
        "education_coursework": (("教育", "课程", "education", "academic"), ("课程", "course")),
        "education_honors": (("教育", "在校", "education", "academic"), ("荣誉", "奖学金", "honor", "scholarship")),
        "internship_company": (("实习", "internship"), ("公司", "单位", "company", "employer")),
        "internship_title": (("实习", "internship"), ("岗位", "职位", "position", "title")),
        "internship_start": (("实习", "internship"), ("开始", "起始", "start")),
        "internship_end": (("实习", "internship"), ("结束", "截止", "end")),
        "project_name": (("项目", "project"), ("名称", "name")),
        "project_role": (("项目", "project"), ("角色", "职责", "role")),
        "project_start": (("项目", "project"), ("开始", "起始", "start")),
        "project_end": (("项目", "project"), ("结束", "截止", "end")),
        "competition_name": (("比赛", "竞赛", "荣誉", "获奖", "奖项", "competition", "contest", "honor", "award"), ("名称", "项目", "name")),
        "competition_role": (("比赛", "竞赛", "荣誉", "获奖", "competition", "contest", "honor", "award"), ("角色", "职责", "role")),
        "competition_award": (("比赛", "竞赛", "荣誉", "获奖", "奖项", "competition", "contest", "honor", "award"), ("奖", "名次", "等级", "award", "prize")),
        "competition_level": (("比赛", "竞赛", "荣誉", "获奖", "competition", "contest", "honor", "award"), ("级别", "等级", "level")),
        "competition_organizer": (("比赛", "竞赛", "荣誉", "获奖", "competition", "contest", "honor", "award"), ("主办", "组织", "organizer")),
        "competition_date": (("比赛", "竞赛", "荣誉", "获奖", "competition", "contest", "honor", "award"), ("时间", "日期", "date", "time")),
    }
    markers = section_rules.get(key)
    if markers and any(normalize(value) in section for value in markers[0]) and any(normalize(value) in compact for value in markers[1]):
        score = max(score, 0.96)
    return score


def indexed_profile_value(profile: Dict[str, Any], field: Dict[str, Any], key: str, fallback: str) -> str:
    try:
        index = max(0, int(field.get("repeat_index", 0)))
    except (TypeError, ValueError):
        index = 0
    mappings = {
        "school": ("education", "school"), "degree": ("education", "degree"),
        "major": ("education", "major"), "gpa": ("education", "gpa"),
        "education_start": ("education", "start_date"), "education_end": ("education", "end_date"),
        "education_rank": ("education", "rank"), "education_description": ("education", "description"),
        "education_research": ("education", "research_results"), "education_coursework": ("education", "coursework"),
        "education_honors": ("education", "honors"),
        "internship_company": ("internships", "company"), "internship_title": ("internships", "title"),
        "internship_start": ("internships", "start_date"), "internship_end": ("internships", "end_date"),
        "project_name": ("projects", "name"), "project_role": ("projects", "role"),
        "project_start": ("projects", "start_date"), "project_end": ("projects", "end_date"),
        "competition_name": ("competitions", "name"), "competition_role": ("competitions", "role"),
        "competition_award": ("competitions", "award"), "competition_level": ("competitions", "level"),
        "competition_organizer": ("competitions", "organizer"), "competition_date": ("competitions", "date"),
    }
    mapping = mappings.get(key)
    if not mapping:
        return fallback
    collection = profile.get(mapping[0], [])
    if not isinstance(collection, list) or index >= len(collection) or not isinstance(collection[index], dict):
        return fallback if index == 0 else ""
    value = collection[index].get(mapping[1], "")
    return "\n".join(str(item) for item in value if item) if isinstance(value, list) else str(value)


def alias_score(text: str, aliases: Iterable[str]) -> float:
    compact = normalize(text)
    if not compact:
        return 0.0
    best = 0.0
    for alias in aliases:
        target = normalize(alias)
        if not target:
            continue
        if compact == target:
            best = max(best, 1.0)
        elif target in compact and (len(target) >= 4 or len(target) >= 2 and re.search(r"[\u4e00-\u9fff]", target)):
            best = max(best, 0.9)
        elif compact in target and len(compact) >= 4:
            best = max(best, 0.78)
    return best


def _coerce_date(value: str, field_type: str) -> str:
    numbers = re.findall(r"\d+", value)
    if field_type == "month" and len(numbers) >= 2:
        return f"{int(numbers[0]):04d}-{int(numbers[1]):02d}"
    if field_type == "date" and len(numbers) >= 3:
        return f"{int(numbers[0]):04d}-{int(numbers[1]):02d}-{int(numbers[2]):02d}"
    return value


def _option_value(value: str, options: Any) -> str:
    if not isinstance(options, list) or not options:
        return value
    desired = normalize(value)
    if not desired:
        return value
    best_value, best_score = value, 0.0
    for option in options:
        if isinstance(option, dict):
            option_value = str(option.get("value", ""))
            option_text = str(option.get("text", option_value))
        else:
            option_value = option_text = str(option)
        candidate = normalize(option_text + option_value)
        if candidate == desired:
            return option_value or option_text
        if desired in candidate or candidate in desired:
            score = min(len(desired), len(candidate)) / max(len(desired), len(candidate))
            if score > best_score:
                best_value, best_score = option_value or option_text, score
    return best_value if best_score >= 0.45 else value


def extract_keywords(text: str, limit: int = 12) -> List[str]:
    stop = {"the", "and", "with", "for", "you", "your", "our", "this", "that", "will", "job", "role", "工作", "负责", "相关", "以及", "进行", "能够", "具有", "岗位", "要求"}
    tokens = re.findall(r"[A-Za-z][A-Za-z0-9+#.-]{2,}|[\u4e00-\u9fff]{2,6}", text.lower())
    counts = Counter(token for token in tokens if token not in stop)
    return [token for token, _ in counts.most_common(limit)]


def local_plan(profile: Dict[str, Any], fields: Iterable[Dict[str, Any]], page_context: Dict[str, Any]) -> Dict[str, Any]:
    values = profile_values(profile)
    items = []
    for field in fields:
        field_id = str(field.get("field_id", ""))
        if not field_id or field.get("type") in {"password", "file", "hidden", "submit", "button"}:
            continue
        description = field_text(field)
        ranked = sorted(
            ((field_score(field, key, aliases), key) for key, aliases in ALIASES.items()),
            reverse=True,
        )
        confidence, key = ranked[0] if ranked else (0.0, "")
        value = indexed_profile_value(profile, field, key, values.get(key, ""))
        if confidence < 0.78 or not value:
            continue
        if key == "email" and not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", value):
            continue
        if key == "phone" and len(re.sub(r"\D", "", value)) < 7:
            continue
        value = _coerce_date(value, str(field.get("type", "")))
        value = _option_value(value, field.get("options"))
        items.append(
            {
                "field_id": field_id,
                "label": str(field.get("label", description)),
                "value": value,
                "confidence": round(confidence, 2),
                "source": "profile",
                "reason": f"本地规则映射到档案字段 {key}",
                "requires_review": key in REVIEW_KEYS,
            }
        )
    title = str(page_context.get("title", ""))
    return {
        "job": {"company": "", "title": title[:120], "keywords": extract_keywords(str(page_context.get("text", "")))},
        "items": items,
        "warnings": ["当前为本地基础模式：不会改写经历，复杂问题会留空。"],
    }


def sanitize_plan(plan: Any, fields: Iterable[Dict[str, Any]], profile: Dict[str, Any] | None = None) -> Dict[str, Any]:
    allowed = {str(field.get("field_id", "")): field for field in fields}
    profile_text = normalize(str(profile or {}))
    if not isinstance(plan, dict):
        return {"job": {"company": "", "title": "", "keywords": []}, "items": [], "warnings": ["无有效填写计划"]}
    clean_items = []
    seen = set()
    for item in plan.get("items", []):
        if not isinstance(item, dict):
            continue
        field_id = str(item.get("field_id", ""))
        value = str(item.get("value", "")).strip()
        if field_id not in allowed or field_id in seen or not value:
            continue
        seen.add(field_id)
        try:
            confidence = float(item.get("confidence", 0))
        except (TypeError, ValueError):
            confidence = 0.0
        if not math.isfinite(confidence):
            confidence = 0.0
        source = str(item.get("source", "profile"))
        if source not in {"profile", "optimized", "manual"}:
            source = "manual"
        reason = str(item.get("reason", ""))
        requires_review = bool(item.get("requires_review", source != "profile")) or source != "profile"
        if profile is not None and source == "profile" and normalize(value) not in profile_text:
            source = "manual"
            requires_review = True
            reason = (reason + "；" if reason else "") + "该值未能与事实档案逐字核对"
        clean_items.append(
            {
                "field_id": field_id,
                "label": str(item.get("label") or allowed[field_id].get("label", "")),
                "value": value,
                "confidence": max(0.0, min(1.0, confidence)),
                "source": source,
                "reason": reason,
                "requires_review": requires_review,
            }
        )
    job = plan.get("job", {}) if isinstance(plan.get("job"), dict) else {}
    warnings = plan.get("warnings", []) if isinstance(plan.get("warnings"), list) else []
    return {
        "job": {
            "company": str(job.get("company", "")),
            "title": str(job.get("title", "")),
            "keywords": [str(x) for x in job.get("keywords", []) if str(x).strip()] if isinstance(job.get("keywords"), list) else [],
        },
        "items": clean_items,
        "warnings": [str(x) for x in warnings if str(x).strip()],
    }
