from __future__ import annotations

import json
import math
from typing import Any, Dict

from .planner import extract_keywords, normalize


def _profile_text(profile: Dict[str, Any]) -> str:
    safe = dict(profile)
    safe["source_text"] = ""
    return json.dumps(safe, ensure_ascii=False)


def _profile_facts(profile: Dict[str, Any]):
    facts = []
    for skill in profile.get("skills", []) if isinstance(profile.get("skills"), list) else []:
        if str(skill).strip():
            facts.append(("技能", str(skill).strip()))
    for key, label in (("summary", "职业简介"), ("self_evaluation", "自我评价")):
        if str(profile.get(key, "")).strip():
            facts.append((label, str(profile[key]).strip()))
    sections = {
        "education": ("教育", ("school", "degree", "major", "gpa", "rank", "description"), ("research_results", "coursework", "honors")),
        "internships": ("实习", ("company", "title"), ("highlights",)),
        "experience": ("工作经历", ("company", "title"), ("highlights",)),
        "projects": ("项目", ("name", "role", "description"), ("highlights",)),
        "competitions": ("比赛", ("name", "role", "award", "level"), ("highlights",)),
    }
    for section, (label, scalar_keys, list_keys) in sections.items():
        for item in profile.get(section, []) if isinstance(profile.get(section), list) else []:
            if not isinstance(item, dict):
                continue
            for key in scalar_keys:
                value = str(item.get(key, "")).strip()
                if value:
                    facts.append((label, value))
            for key in list_keys:
                for value in item.get(key, []) if isinstance(item.get(key), list) else []:
                    if str(value).strip():
                        facts.append((label, str(value).strip()))
    for item in profile.get("other_sections", []) if isinstance(profile.get("other_sections"), list) else []:
        if not isinstance(item, dict):
            continue
        label = str(item.get("title", "")).strip() or "未归类信息"
        content = str(item.get("content", "")).strip()
        if content:
            facts.append((label, content))
    return facts


def _clean_requirement(value: str) -> str:
    text = str(value).strip()
    for prefix in ("需要", "要求", "具备", "具有", "熟悉", "掌握", "负责"):
        if text.startswith(prefix):
            text = text[len(prefix):]
            break
    return text.rstrip("和及与、，").strip()


def local_job_analysis(profile: Dict[str, Any], job: Dict[str, Any]) -> Dict[str, Any]:
    description = str(job.get("description", ""))
    keywords = extract_keywords(description, 20)
    profile_text = normalize(_profile_text(profile))
    skills = [str(value) for value in profile.get("skills", []) if str(value).strip()]
    matched_skills = [skill for skill in skills if normalize(skill) in normalize(description)]
    keyword_matches = [keyword for keyword in keywords if normalize(keyword) in profile_text]
    denominator = max(1, min(12, len(keywords)))
    score = min(92, round(30 + 45 * len(keyword_matches) / denominator + 20 * len(matched_skills) / max(1, len(skills))))
    missing = [keyword for keyword in keywords if keyword not in keyword_matches][:8]
    reordered = sorted(skills, key=lambda value: (normalize(value) not in normalize(description), skills.index(value)))
    strengths = matched_skills[:6] or keyword_matches[:6]
    matched_evidence = []
    seen_evidence = set()
    for source, fact in _profile_facts(profile):
        fact_normalized = normalize(fact)
        requirement = next((
            cleaned for keyword in keywords
            if (cleaned := _clean_requirement(keyword)) and normalize(cleaned) in fact_normalized
        ), "")
        if not requirement and fact_normalized and fact_normalized in normalize(description):
            requirement = fact
        if requirement and fact_normalized not in seen_evidence:
            seen_evidence.add(fact_normalized)
            matched_evidence.append({"requirement": requirement, "evidence": fact, "source": source})
        if len(matched_evidence) >= 12:
            break
    suggestions = []
    if missing:
        suggestions.append("核对缺失关键词是否属于真实经历；只有确实具备时才补入简历。")
    if profile.get("summary"):
        suggestions.append("在个人简介中优先呈现与岗位最相关的既有经验。")
    return {
        "match_score": score,
        "role_summary": f"{job.get('company', '')} {job.get('title', '')}".strip(),
        "strengths": strengths,
        "gaps": missing,
        "keywords": keywords[:12],
        "suggestions": suggestions,
        "matched_evidence": matched_evidence,
        "tailored_summary": str(profile.get("summary", "")),
        "tailored_skills": reordered,
        "experience_rewrites": [],
        "factual_warnings": ["当前为本地分析模式：只做关键词匹配，没有改写经历。"],
    }


def sanitize_job_analysis(result: Any, profile: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(result, dict):
        return local_job_analysis(profile, {})
    try:
        score = float(result.get("match_score", 0))
    except (TypeError, ValueError):
        score = 0
    if not math.isfinite(score):
        score = 0

    def strings(name: str, limit: int = 20):
        values = result.get(name, [])
        return [str(value).strip() for value in values[:limit] if str(value).strip()] if isinstance(values, list) else []

    existing_skills = [str(value) for value in profile.get("skills", []) if str(value).strip()]
    requested_skills = strings("tailored_skills", 50)
    tailored_skills = [skill for skill in requested_skills if any(normalize(skill) == normalize(existing) for existing in existing_skills)]
    tailored_skills += [skill for skill in existing_skills if skill not in tailored_skills]

    rewrites = []
    source_experience = profile.get("experience", []) if isinstance(profile.get("experience"), list) else []
    for value in result.get("experience_rewrites", []) if isinstance(result.get("experience_rewrites"), list) else []:
        if not isinstance(value, dict):
            continue
        try:
            index = int(value.get("experience_index", -1))
        except (TypeError, ValueError):
            continue
        if 0 <= index < len(source_experience):
            bullets = [str(item).strip() for item in value.get("bullets", []) if str(item).strip()] if isinstance(value.get("bullets"), list) else []
            rewrites.append({"experience_index": index, "bullets": bullets[:10], "requires_review": True})

    matched_evidence = []
    profile_text = normalize(_profile_text(profile))
    for value in result.get("matched_evidence", []) if isinstance(result.get("matched_evidence"), list) else []:
        if not isinstance(value, dict):
            continue
        requirement = str(value.get("requirement", "")).strip()
        evidence = str(value.get("evidence", "")).strip()
        source = str(value.get("source", "")).strip()
        # The model is instructed to quote an existing fact. Enforce that here
        # so the UI never presents a model invention as resume evidence.
        if requirement and evidence and normalize(evidence) and normalize(evidence) in profile_text:
            matched_evidence.append({"requirement": requirement[:300], "evidence": evidence[:1000], "source": source[:80] or "在线简历"})
        if len(matched_evidence) >= 12:
            break

    return {
        "match_score": max(0, min(100, round(score))),
        "role_summary": str(result.get("role_summary", "")),
        "strengths": strings("strengths"),
        "gaps": strings("gaps"),
        "keywords": strings("keywords"),
        "suggestions": strings("suggestions"),
        "matched_evidence": matched_evidence,
        "tailored_summary": str(result.get("tailored_summary", profile.get("summary", ""))).strip(),
        "tailored_skills": tailored_skills,
        "experience_rewrites": rewrites,
        "factual_warnings": strings("factual_warnings") + ["AI 生成的填写内容必须经用户确认后才能使用。"],
    }


def variant_from_analysis(analysis: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "summary": analysis.get("tailored_summary", ""),
        "skills": analysis.get("tailored_skills", []),
        "experience_rewrites": analysis.get("experience_rewrites", []),
        "keywords": analysis.get("keywords", []),
        "requires_review": True,
    }
