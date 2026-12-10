import json
import os
from typing import TypedDict
from google import genai
from google.genai import types
from langgraph.graph import END, StateGraph
from app.rag import retrieve_brand_context

client = genai.Client(
    api_key=os.getenv("GEMINI_API_KEY"),
    http_options=types.HttpOptions(timeout=25000),
)
FALLBACK_MODELS = ["gemini-3.6-flash", "gemini-3.5-flash", "gemini-3.5-flash-lite"]

PLATFORM_RULES = {
    "x": "Max 280 characters total. Punchy, concise, max 2 hashtags.",
    "linkedin": "150-300 words. Short paragraphs, scannable, 3-5 hashtags.",
    "instagram": "Engaging visual-first caption, line breaks, 5-8 hashtags.",
    "tiktok": "Short, hook-first caption, energetic tone, 3-5 hashtags.",
    "youtube": "Clear, engaging description with a hook and CTA, 3-5 hashtags.",
}


class AgentState(TypedDict):
    topic: str
    platform: str
    tone: str
    target_audience: str
    brand_context: list[str]
    research_notes: str
    draft: str
    formatted_post: str
    critic_approved: bool
    critic_feedback: str
    revision_count: int
    trace: list[str]


def _format_brand_context(context: list[str]) -> str:
    if not context:
        return "None provided."
    return "\n".join(f"- {chunk}" for chunk in context)


def _call_llm(prompt: str, system: str, json_mode: bool = False) -> str:
    config = types.GenerateContentConfig(
        system_instruction=system,
        temperature=0.7,
        response_mime_type="application/json" if json_mode else "text/plain",
    )
    last_err = None
    for model in FALLBACK_MODELS:
        try:
            resp = client.models.generate_content(model=model, contents=prompt, config=config)
            return resp.text
        except Exception as e:
            last_err = e
            continue
    raise last_err


# Node 1: Trend Researcher + Brand RAG
def researcher_node(state: AgentState) -> dict:
    context = retrieve_brand_context(f"{state['topic']} {state['platform']}")
    brand_text = _format_brand_context(context)
    prompt = (
        f"USER TOPIC (strictly focus on this): {state['topic']}\n"
        f"Target Audience: {state['target_audience']}\n"
        f"Platform: {state['platform']}\n\n"
        f"Brand Voice & Style Guidelines (use for TONE and STYLE only—do NOT change the topic):\n"
        f"{brand_text}\n\n"
        "List 3 sharp, relevant angles or hooks strictly about the USER TOPIC above. "
        "Do NOT inject unrelated technologies, tools, or subjects from the brand guidelines unless they are part of the user topic."
    )
    notes = _call_llm(
        prompt,
        "You are a social media trend researcher. Stay strictly on the user's topic.",
    )
    return {
        "brand_context": context,
        "research_notes": notes,
        "trace": state["trace"] + [f"researcher (retrieved {len(context)} brand chunks)"],
    }


# Node 2: Copywriter
def copywriter_node(state: AgentState) -> dict:
    brand_text = _format_brand_context(state["brand_context"])
    feedback_section = (
        f"\nPrevious critic feedback to fix:\n{state['critic_feedback']}\n"
        if state.get("critic_feedback")
        else ""
    )
    prompt = (
        f"USER TOPIC (primary subject—must be the core focus): {state['topic']}\n"
        f"Tone: {state['tone']}\n"
        f"Audience: {state['target_audience']}\n\n"
        f"Research Angles:\n{state['research_notes']}\n\n"
        f"Brand Guidelines (for TONE, STRUCTURE, and CTA style only):\n{brand_text}\n"
        f"{feedback_section}\n"
        "Rules:\n"
        "- Write a compelling social media post strictly about the USER TOPIC.\n"
        "- Do NOT force unrelated tools, languages, or themes (e.g., Docker, Python, FastAPI, AI) from the brand guidelines unless the user topic explicitly mentions them.\n"
        "- Apply only the tone, formatting, and call-to-action rules from the brand guidelines."
    )
    draft = _call_llm(
        prompt,
        "You are a senior social media copywriter. Always prioritize the user's exact topic over background brand examples.",
    )
    return {
        "draft": draft,
        "revision_count": state["revision_count"] + 1,
        "trace": state["trace"] + [f"copywriter (attempt {state['revision_count'] + 1})"],
    }


# Node 3: Platform Formatter
def formatter_node(state: AgentState) -> dict:
    rules = PLATFORM_RULES.get(state["platform"].lower(), PLATFORM_RULES["x"])
    prompt = (
        f"USER TOPIC: {state['topic']}\n"
        f"Platform: {state['platform']}\n"
        f"Rules: {rules}\n\n"
        f"Raw Draft:\n{state['draft']}\n\n"
        "Reformat this draft strictly for the platform rules while preserving the exact USER TOPIC and meaning. "
        "Make sure hashtags directly match the USER TOPIC. Return only the final post text."
    )
    formatted = _call_llm(
        prompt,
        "You are a social media platform formatting specialist.",
    )
    return {
        "formatted_post": formatted.strip(),
        "trace": state["trace"] + ["formatter"],
    }


# Node 4: Brand, Topic & Safety Critic
def critic_node(state: AgentState) -> dict:
    rules = PLATFORM_RULES.get(state["platform"].lower(), PLATFORM_RULES["x"])
    brand_text = _format_brand_context(state["brand_context"])
    prompt = (
        f"ORIGINAL USER TOPIC: {state['topic']}\n"
        f"Platform: {state['platform']} ({rules})\n"
        f"Brand Guidelines (tone/style only):\n{brand_text}\n\n"
        f"Post to review:\n{state['formatted_post']}\n\n"
        "Evaluation criteria:\n"
        "1. Topic Relevance: Is the post directly and accurately about the ORIGINAL USER TOPIC? Reject if it drifts off-topic or injects unrelated technologies/subjects.\n"
        "2. Platform Rules: Does it follow the length and hashtag rules for the platform?\n"
        "3. Brand Tone & Safety: Does it match the requested tone/CTA style without being unsafe?\n\n"
        'Return JSON: {"approved": true/false, "feedback": "short reason or specific revision instruction"}'
    )
    raw = _call_llm(
        prompt,
        "You are a strict topic-relevance, brand-voice, and safety critic. Reject posts that drift from the user's topic or violate platform rules.",
        json_mode=True,
    )
    verdict = json.loads(raw)
    approved = bool(verdict.get("approved", True))
    feedback = verdict.get("feedback", "")
    return {
        "critic_approved": approved,
        "critic_feedback": feedback,
        "trace": state["trace"] + [f"critic (approved={approved})"],
    }


def should_revise(state: AgentState) -> str:
    if state["critic_approved"] or state["revision_count"] >= 2:
        return END
    return "copywriter"


builder = StateGraph(AgentState)
builder.add_node("researcher", researcher_node)
builder.add_node("copywriter", copywriter_node)
builder.add_node("formatter", formatter_node)
builder.add_node("critic", critic_node)

builder.set_entry_point("researcher")
builder.add_edge("researcher", "copywriter")
builder.add_edge("copywriter", "formatter")
builder.add_edge("formatter", "critic")
builder.add_conditional_edges("critic", should_revise, {"copywriter": "copywriter", END: END})

orchestrator_graph = builder.compile()