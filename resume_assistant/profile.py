from __future__ import annotations

import copy
import re
from typing import Any, Dict, Iterable, List, Tuple


EDUCATION_TEMPLATE: Dict[str, Any] = {
    "school": "",
    "degree": "",
    "major": "",
    "location": "",
    "start_date": "",
    "end_date": "",
    "gpa": "",
    "rank": "",
    "research_results": [],
    "coursework": [],
    "honors": [],
    "description": "",
}

EXPERIENCE_TEMPLATE: Dict[str, Any] = {
    "company": "",
    "title": "",
    "location": "",
    "start_date": "",
    "end_date": "",
    "current": False,
    "highlights": [],
}

PROJECT_TEMPLATE: Dict[str, Any] = {
    "name": "",
    "role": "",
    "start_date": "",
    "end_date": "",
    "url": "",
    "description": "",
    "highlights": [],
}

COMPETITION_TEMPLATE: Dict[str, Any] = {
    "name": "",
    "role": "",
    "level": "",
    "award": "",
    "organizer": "",
    "date": "",
    "highlights": [],
}

DEFAULT_PROFILE: Dict[str, Any] = {
    "version": 2,
    "basics": {
        "full_name": "",
        "preferred_name": "",
        "email": "",
        "phone": "",
        "wechat": "",
        "location": "",
        "linkedin": "",
        "github": "",
        "portfolio": "",
        "website": "",
    },
    "target": {
        "role": "",
        "salary": "",
        "availability": "",
        "work_authorization": "",
        "requires_sponsorship": "",
        "willing_to_relocate": "",
    },
    "summary": "",
    "self_evaluation": "",
    "education": [],
    "internships": [],
    "experience": [],
    "projects": [],
    "competitions": [],
    "skills": [],
    "languages": [],
    "certifications": [],
    "links": [],
    "other_sections": [],
    "source_text": "",
}


def _object_schema(template: Dict[str, Any]) -> Dict[str, Any]:
    properties: Dict[str, Any] = {}
    for key, value in template.items():
        if isinstance(value, bool):
            properties[key] = {"type": "boolean"}
        elif isinstance(value, list):
            properties[key] = {"type": "array", "items": {"type": "string"}}
        else:
            properties[key] = {"type": "string"}
    return {
        "type": "object",
        "additionalProperties": False,
        "required": list(template.keys()),
        "properties": properties,
    }


PROFILE_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": list(DEFAULT_PROFILE.keys()),
    "properties": {
        "version": {"type": "integer"},
        "basics": _object_schema(DEFAULT_PROFILE["basics"]),
        "target": _object_schema(DEFAULT_PROFILE["target"]),
        "summary": {"type": "string"},
        "self_evaluation": {"type": "string"},
        "education": {"type": "array", "items": _object_schema(EDUCATION_TEMPLATE)},
        "internships": {"type": "array", "items": _object_schema(EXPERIENCE_TEMPLATE)},
        "experience": {"type": "array", "items": _object_schema(EXPERIENCE_TEMPLATE)},
        "projects": {"type": "array", "items": _object_schema(PROJECT_TEMPLATE)},
        "competitions": {"type": "array", "items": _object_schema(COMPETITION_TEMPLATE)},
        "skills": {"type": "array", "items": {"type": "string"}},
        "languages": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["name", "proficiency"],
                "properties": {"name": {"type": "string"}, "proficiency": {"type": "string"}},
            },
        },
        "certifications": {"type": "array", "items": {"type": "string"}},
        "links": {"type": "array", "items": {"type": "string"}},
        "other_sections": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["title", "content"],
                "properties": {"title": {"type": "string"}, "content": {"type": "string"}},
            },
        },
        "source_text": {"type": "string"},
    },
}


def blank_profile() -> Dict[str, Any]:
    return copy.deepcopy(DEFAULT_PROFILE)


def _text(value: Any) -> str:
    return "" if value is None else str(value).strip()


def _strings(value: Any) -> List[str]:
    return [_text(item) for item in value if _text(item)] if isinstance(value, list) else []


def _normalize_collection(candidate: Any, template: Dict[str, Any]) -> List[Dict[str, Any]]:
    result: List[Dict[str, Any]] = []
    if not isinstance(candidate, list):
        return result
    for value in candidate:
        if not isinstance(value, dict):
            continue
        item: Dict[str, Any] = {}
        for key, default in template.items():
            if isinstance(default, bool):
                item[key] = bool(value.get(key, False))
            elif isinstance(default, list):
                item[key] = _strings(value.get(key, []))
            else:
                item[key] = _text(value.get(key, ""))
        if any(item[key] for key in item if key != "current"):
            result.append(item)
    return result


def normalize_profile(candidate: Any) -> Dict[str, Any]:
    """Normalize model/user data and migrate v1 profiles without dropping facts."""
    result = blank_profile()
    if not isinstance(candidate, dict):
        return result

    for section in ("basics", "target"):
        source = candidate.get(section, {})
        if isinstance(source, dict):
            for key in result[section]:
                result[section][key] = _text(source.get(key, ""))

    result["summary"] = _text(candidate.get("summary", ""))
    result["self_evaluation"] = _text(candidate.get("self_evaluation", ""))
    result["source_text"] = _text(candidate.get("source_text", ""))
    for name in ("skills", "certifications", "links"):
        result[name] = _strings(candidate.get(name, []))

    result["education"] = _normalize_collection(candidate.get("education"), EDUCATION_TEMPLATE)
    result["internships"] = _normalize_collection(candidate.get("internships"), EXPERIENCE_TEMPLATE)
    result["experience"] = _normalize_collection(candidate.get("experience"), EXPERIENCE_TEMPLATE)
    result["projects"] = _normalize_collection(candidate.get("projects"), PROJECT_TEMPLATE)
    result["competitions"] = _normalize_collection(candidate.get("competitions"), COMPETITION_TEMPLATE)

    for value in candidate.get("languages", []) if isinstance(candidate.get("languages"), list) else []:
        if isinstance(value, dict) and (_text(value.get("name")) or _text(value.get("proficiency"))):
            result["languages"].append({"name": _text(value.get("name")), "proficiency": _text(value.get("proficiency"))})
    for value in candidate.get("other_sections", []) if isinstance(candidate.get("other_sections"), list) else []:
        if isinstance(value, dict) and (_text(value.get("title")) or _text(value.get("content"))):
            result["other_sections"].append({"title": _text(value.get("title")), "content": _text(value.get("content"))})

    # v1 used summary as the only personal narrative; retain it as self evaluation too.
    if not result["self_evaluation"] and int(candidate.get("version", 1) or 1) < 2:
        result["self_evaluation"] = result["summary"]
    result["version"] = 2
    return result


SECTION_HEADINGS: Dict[str, Tuple[str, ...]] = {
    "education": (
        "学历与教育", "教育与培训", "教育背景", "学历背景", "教育经历", "学业经历", "学习经历", "院校经历", "教育",
        "educational background", "academic background", "academic history", "education and training", "qualifications", "education",
    ),
    "internships": (
        "实习与实践", "实践实习", "实习经历", "实习经验", "校外实习", "企业实践",
        "internship experience", "industrial experience", "internships", "internship",
    ),
    "experience": (
        "工作经历", "职业经历", "职业背景", "职业经验", "任职经历", "就业经历", "工作经验",
        "professional experience", "employment history", "career history", "work experience", "employment", "experience",
    ),
    "projects": (
        "项目经历", "项目经验", "项目实践", "代表项目", "科研项目", "课程项目", "项目成果", "项目",
        "selected projects", "academic projects", "project experience", "projects",
    ),
    "competitions": (
        "比赛经历", "竞赛经历", "竞赛获奖", "荣誉奖项", "获奖经历", "获奖情况", "奖励荣誉", "所获荣誉", "比赛", "竞赛",
        "achievements and awards", "honors and awards", "awards and honors", "competitions", "awards",
    ),
    "skills": (
        "技能特长", "专业技能", "专业特长", "个人技能", "技术能力", "技术栈", "能力标签", "核心能力", "技能",
        "technical skills", "key competencies", "areas of expertise", "competencies", "capabilities", "expertise", "skills",
    ),
    "self_evaluation": (
        "自我评价", "个人评价", "个人陈述", "个人概述", "自我总结", "个人优势", "个人简介", "自我介绍", "关于我",
        "personal statement", "personal profile", "career profile", "self assessment", "summary", "profile",
    ),
    "research": (
        "科研成果", "科研产出", "学术成果", "论文发表", "论文与专利", "研究成果",
        "research output", "research results", "academic achievements", "publications",
    ),
    "certifications": ("资格证书", "资质认证", "专业认证", "证书", "certificates", "certifications"),
    "languages": ("语言能力", "外语水平", "语言技能", "language skills", "languages"),
}


def _heading(line: str) -> Tuple[str, str] | None:
    compact = re.sub(r"\s+", " ", line).strip()
    compact = re.sub(r"^(?:[#*•·◆◇■□▶▷]+|\d{1,2}\s*[.)、/-])\s*", "", compact)
    compact = compact.strip("【】[]（）()<>《》|/·—–- ")
    for section, aliases in SECTION_HEADINGS.items():
        alias_norms = {re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "", value.lower()) for value in aliases}
        for alias in sorted(aliases, key=len, reverse=True):
            match = re.match(rf"^{re.escape(alias)}(?:\s*[/|·—–-]\s*)?\s*[:：]?\s*(.*)$", compact, re.I)
            if match and (len(compact) <= len(alias) + 80):
                inline = match.group(1).strip("【】[]（）()<>《》|/·—–- ")
                inline_norm = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "", inline.lower())
                if inline_norm in alias_norms:
                    inline = ""
                return section, inline
    return None


def _section_blocks(lines: Iterable[str]) -> Tuple[Dict[str, List[str]], List[Dict[str, str]]]:
    sections: Dict[str, List[str]] = {}
    other: List[Dict[str, str]] = []
    active = ""
    active_title = ""
    unknown_lines: List[str] = []
    for line in lines:
        detected = _heading(line)
        if detected:
            if active == "other" and unknown_lines:
                other.append({"title": active_title or "其他信息", "content": "\n".join(unknown_lines).strip()})
                unknown_lines = []
            active, inline = detected
            active_title = line.split("：", 1)[0].split(":", 1)[0].strip()
            sections.setdefault(active, [])
            if inline:
                sections[active].append(inline)
            continue
        if active and active != "other":
            sections.setdefault(active, []).append(line)
        elif active == "other":
            unknown_lines.append(line)
    if active == "other" and unknown_lines:
        other.append({"title": active_title or "其他信息", "content": "\n".join(unknown_lines).strip()})
    return sections, other


def _single_experience(lines: List[str]) -> Dict[str, Any]:
    item = copy.deepcopy(EXPERIENCE_TEMPLATE)
    if not lines:
        return item
    first = lines[0]
    dates = re.findall(r"(?:19|20)\d{2}[./年-]?\d{0,2}", " ".join(lines[:3]))
    item["start_date"] = dates[0] if dates else ""
    item["end_date"] = dates[1] if len(dates) > 1 else ""
    parts = [value.strip() for value in re.split(r"[|｜·•]", first) if value.strip()]
    item["company"] = parts[0] if parts else first
    item["title"] = parts[1] if len(parts) > 1 else ""
    item["highlights"] = [line.lstrip("-•· ").strip() for line in lines[1:] if line.strip()]
    return item


def heuristic_profile_from_text(text: str) -> Dict[str, Any]:
    """High-confidence local extraction while preserving the complete uploaded text."""
    profile = blank_profile()
    clean = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    profile["source_text"] = clean
    lines = [re.sub(r"\s+", " ", line).strip(" |\t") for line in clean.split("\n")]
    nonempty = [line for line in lines if line]

    email = re.search(r"(?<![\w.+-])[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}(?![\w.-])", clean, re.I)
    mobile = re.search(r"(?<!\d)(?:\+?86[-\s]?)?1[3-9]\d(?:[-\s]?\d){8}(?!\d)", clean)
    labelled_phone = re.search(r"(?:电话|电话号码|手机|手机号|手机号码|联系电话|联络电话|移动电话|联系方式|phone|mobile|telephone|tel)\s*[:：]?\s*(\+?[\d][\d\s()\-]{6,}\d)", clean, re.I)
    phone = mobile or labelled_phone
    wechat = re.search(r"(?:微信(?:号|ID|账号)?|wechat(?:\s*id)?|weixin|wx)\s*[:：]?\s*([A-Za-z0-9][A-Za-z0-9_-]{4,})", clean, re.I)
    profile["basics"]["email"] = email.group(0) if email else ""
    if phone:
        raw_phone = phone.group(0) if mobile else phone.group(1)
        profile["basics"]["phone"] = re.sub(r"[\s-]+", "", raw_phone)
    profile["basics"]["wechat"] = wechat.group(1) if wechat else ""

    urls = re.findall(r"https?://[^\s|，,；;]+", clean)
    for url in urls:
        lower = url.lower()
        if "linkedin.com" in lower:
            profile["basics"]["linkedin"] = url
        elif "github.com" in lower:
            profile["basics"]["github"] = url
        elif not profile["basics"]["portfolio"]:
            profile["basics"]["portfolio"] = url
    profile["links"] = urls

    headings = {alias.lower() for aliases in SECTION_HEADINGS.values() for alias in aliases}
    for line in nonempty[:8]:
        if line.lower().strip("：:") in headings or "@" in line or re.search(r"https?://|\d{5,}", line):
            continue
        if 1 <= len(line) <= 40:
            profile["basics"]["full_name"] = line
            break

    sections, _ = _section_blocks(nonempty)
    if sections.get("skills"):
        skill_text = "，".join(sections["skills"])
        profile["skills"] = [item.strip("•·- \t") for item in re.split(r"[,，、|;；/\n]", skill_text) if item.strip("•·- \t")]
    if sections.get("certifications"):
        certificate_text = "，".join(sections["certifications"])
        profile["certifications"] = [item.strip("•- ") for item in re.split(r"[,，、;；\n]", certificate_text) if item.strip("•- ")]
    if sections.get("languages"):
        for line in sections["languages"]:
            parts = [part.strip() for part in re.split(r"[:：|｜·]", line, maxsplit=1)]
            if parts and parts[0]:
                profile["languages"].append({"name": parts[0], "proficiency": parts[1] if len(parts) > 1 else ""})
    if sections.get("self_evaluation"):
        profile["self_evaluation"] = "\n".join(sections["self_evaluation"]).strip()
        profile["summary"] = profile["self_evaluation"]

    if sections.get("education") or sections.get("research"):
        content = sections.get("education", [])
        education = copy.deepcopy(EDUCATION_TEMPLATE)
        education["description"] = "\n".join(content)
        joined = " ".join(content)
        education["gpa"] = (re.search(r"(?:GPA|绩点|平均学分绩|平均成绩|加权平均分|grade point average|weighted average)\s*[:：]?\s*([\d.]+(?:\s*/\s*[\d.]+)?%?)", joined, re.I) or ["", ""])[1]
        education["rank"] = (re.search(r"(?:成绩排名|专业排名|班级排名|排名|rank)\s*[:：]?\s*([^,，;；\s]+)", joined, re.I) or ["", ""])[1]
        education["degree"] = (re.search(r"(?:学历层次|最高学历|学历|学位类型|学位|degree|qualification)\s*[:：]?\s*([^,，;；|｜]+)", joined, re.I) or ["", ""])[1].strip()
        education["major"] = (re.search(r"(?:所学专业|专业名称|学科方向|专业|主修|major|field of study|program)\s*[:：]?\s*([^,，;；|｜]+)", joined, re.I) or ["", ""])[1].strip()
        school_line = next((line for line in content if re.search(r"大学|学院|university|college", line, re.I)), content[0] if content else "")
        school_parts = [part.strip() for part in re.split(r"[|｜·•]", school_line) if part.strip()]
        education["school"] = school_parts[0] if school_parts else ""
        for part in school_parts[1:]:
            if not education["degree"] and re.search(r"本科|学士|硕士|研究生|博士|专科|MBA|BSc|BA|MSc|MA|PhD", part, re.I):
                education["degree"] = part
            elif not education["major"] and not re.search(r"(?:19|20)\d{2}|GPA|绩点|本科|学士|硕士|研究生|博士|专科", part, re.I):
                education["major"] = part
        dates = re.findall(r"(?:19|20)\d{2}(?:[./年-]\d{1,2})?", joined)
        education["start_date"] = dates[0] if dates else ""
        education["end_date"] = dates[1] if len(dates) > 1 else ""
        clean_line = lambda line: line.strip("•·- \t")
        education["research_results"] = [clean_line(line) for line in content if re.search(r"研究|科研|论文|专利|著作|发表|research|publication|patent", line, re.I)]
        education["research_results"].extend(clean_line(line) for line in sections.get("research", []) if clean_line(line) not in education["research_results"])
        education["coursework"] = [clean_line(line) for line in content if re.search(r"课程|coursework|courses?", line, re.I)]
        education["honors"] = [clean_line(line) for line in content if re.search(r"奖学金|荣誉|优秀|honou?r", line, re.I)]
        profile["education"].append(education)

    for section_name in ("internships", "experience"):
        if sections.get(section_name):
            profile[section_name].append(_single_experience(sections[section_name]))
    if sections.get("projects"):
        item = copy.deepcopy(PROJECT_TEMPLATE)
        item["name"] = sections["projects"][0] if sections["projects"] else ""
        item["description"] = "\n".join(sections["projects"])
        item["highlights"] = sections["projects"][1:]
        profile["projects"].append(item)
    if sections.get("competitions"):
        item = copy.deepcopy(COMPETITION_TEMPLATE)
        item["name"] = sections["competitions"][0] if sections["competitions"] else ""
        item["highlights"] = sections["competitions"][1:]
        award = next((line for line in sections["competitions"] if re.search(r"奖|荣誉|award|honou?r|冠军|名次", line, re.I)), "")
        item["award"] = award
        profile["competitions"].append(item)

    recognized_text = {line for values in sections.values() for line in values}
    heading_lines = {line for line in nonempty if _heading(line)}
    leftovers = [line for line in nonempty if line not in recognized_text and line not in heading_lines and line != profile["basics"]["full_name"]]
    if leftovers:
        profile["other_sections"] = [{"title": "未归类原文", "content": "\n".join(leftovers)}]
    return normalize_profile(profile)
