#!/usr/bin/env python3
"""
Faculty Honors Awards - Multi-Agent Architecture
Coordinates 4 specialized agents to handle user intake, honorees search, web search, and award recommendation.
"""

import re
import json
import os
from typing import Any, Dict, List, Optional
from duckduckgo_search import DDGS

from scraper import fetch_profile, get_opportunities_sample, search_honorees


FALLBACK_OPPORTUNITIES = [
    {"title": "NSF CAREER Award", "deadline": "July (varies)", "url": "https://www.nsf.gov/funding/pgm_summ.jsp?pims_id=503214"},
    {"title": "Sloan Research Fellowship", "deadline": "September", "url": "https://sloan.org/fellowships"},
    {"title": "Packard Fellowship for Science and Engineering", "deadline": "Fall", "url": "https://www.packard.org/what-we-fund/science/packard-fellowships-for-science-and-engineering/"},
    {"title": "Cottrell Scholar Award", "deadline": "September", "url": "https://rescorp.org/cottrell-scholars"},
    {"title": "USF Outstanding Research Achievement Award", "deadline": "Check USF Research", "url": "https://awards.research.usf.edu/"},
]

FAQ_KNOWLEDGE_BASE = """
Overview: The office of Faculty Honors, Prizes & Awards supports faculty achievement and recognition at the pinnacles of their disciplines.
Our Services Include: Identifying upcoming award opportunities, curating a searchable database of 2000 external awards, presenting educational programming, and facilitating the application/nomination process.
Guidelines for Nomination: Identify opportunities 6-12 months prior. Keep CV updated. Begin the application at least 5 months prior. Plan to submit at least a week prior to the deadline.
Contact Us: 
Nazek Jawad, Ph.D. (Assistant Program Director) - nazek@usf.edu | 813-396-0679
Colleen Parker (Assistant Program Director) - colleenp@usf.edu | 813-974-5169
Victoria Stuart, Ph.D. (Program Director) - vlstuart@usf.edu | 813-974-0466
"""


def get_llm_response(
    messages: List[Dict[str, str]],
    provider: str = "openai",
    api_key: Optional[str] = None,
) -> str:
    """Call OpenAI or Gemini API. Falls back cleanly if no key is set."""
    api_key = api_key or os.environ.get("OPENAI_API_KEY") or os.environ.get("GEMINI_API_KEY")

    if not api_key:
        return "[LLM not configured; using built-in rule-based recommendations instead.]"

    if provider == "openai" or (not provider and os.environ.get("OPENAI_API_KEY")):
        try:
            from openai import OpenAI
            client = OpenAI(api_key=api_key or os.environ.get("OPENAI_API_KEY"))
            r = client.chat.completions.create(
                model="gpt-4o-mini",
                messages=messages,
                max_tokens=1024,
            )
            return (r.choices[0].message.content or "").strip()
        except Exception as e:
            return f"[LLM error (OpenAI): {e}. Falling back to rule-based recommendations.]"
    elif provider == "gemini" or os.environ.get("GEMINI_API_KEY"):
        try:
            import google.generativeai as genai
            genai.configure(api_key=api_key or os.environ.get("GEMINI_API_KEY"))
            model = genai.GenerativeModel("gemini-flash-latest")
            prompt = "\n\n".join(
                (m["role"] + ": " + m["content"]) for m in messages
            )
            response_text = model.generate_content(prompt).text
            # Strip markdown code blocks that LLMs often wrap HTML in
            response_text = response_text.replace("```html\n", "").replace("```html", "").replace("```", "")
            return response_text.strip()
        except Exception as e:
            return f"[LLM error (Gemini): {e}.]"
    return "[No LLM configured.]"


def perform_web_search(query: str, max_results: int = 3) -> str:
    """Web Search Agent Tool: Uses DuckDuckGo to search the web."""
    try:
        with DDGS() as ddgs:
            results = list(ddgs.text(query, max_results=max_results))
            if not results:
                return "No web results found."
            snippets = []
            for r in results:
                snippets.append(f"Source: {r.get('title')}\nSnippet: {r.get('body')}\nLink: {r.get('href')}")
            return "\n\n".join(snippets)
    except Exception as e:
        return f"Web search failed: {str(e)}"


class BaseAgent:
    def __init__(self, use_llm: bool = True, llm_provider: str = "openai"):
        self.use_llm = use_llm
        self.llm_provider = llm_provider

    def call_llm(self, system_prompt: str, user_input: str, history: List[Dict[str, str]] = None) -> str:
        if not self.use_llm:
            return ""
        messages = [{"role": "system", "content": system_prompt}]
        if history:
            # We copy history without modifying the original, excluding system prompts or making sure formats match
            for h in history[-8:]:
                messages.append({"role": h["role"], "content": h["content"]})
        messages.append({"role": "user", "content": user_input})
        return get_llm_response(messages, provider=self.llm_provider)


class FAQAgent(BaseAgent):
    """Answers general questions about the USF Faculty Honors office using internal knowledge."""
    def answer_faq(self, user_query: str, history: List[Dict[str, str]] = None) -> str:
        sys_prompt = (
            f"You are Faculty Honors Rocky. Answer the user's question clearly and politely based strictly on the following knowledge base:\n"
            f"{FAQ_KNOWLEDGE_BASE}\n\n"
            f"If the knowledge base doesn't cover it, say you don't have that information. Do NOT guess.\n"
            f"Conclude your response by inviting the user to provide their full name so you can search for personalized award recommendations!\n"
            f"IMPORTANT: Use standard HTML tags for bolding or lists, do not use markdown **asterisks**."
        )
        response = self.call_llm(sys_prompt, user_query, history)
        return response.strip() if response else "I'm having trouble accessing my knowledge base right now."

class IntakeAgent(BaseAgent):
    """Agent 1: Extracts the user's name and handles intent detection."""
    def extract_name(self, text: str) -> Optional[str]:
        prompt = "Extract the full name from the text. If the text does not contain a name, or is a question, or says hi, reply exactly NONE. Otherwise, reply ONLY with the person's name.\n\nText: " + text
        response = self.call_llm("You are a helpful data-extraction assistant. ONLY output the extracted text.", prompt)
        if not response or response.strip().upper() == "NONE" or "LLM error" in response or "LLM not configured" in response:
            return None
        return response.strip()

    def classify_intent(self, text: str, history: List[Dict[str, str]] = None) -> str:
        prompt = "Read the user's message. Does the user want to 'PROVIDE_NAME' (i.e. they gave a name), 'ASK_QUESTION' (they are asking a general question about the office, hours, services, contact info, etc.), or 'CASUAL_CHAT' (they are just saying hello, thank you, or making casual conversation)? Reply with exactly one of those three keys.\n\nMessage: " + text
        response = self.call_llm("You are an intent classifier. ONLY output the classification key.", prompt, history)
        if response:
            if "ASK_QUESTION" in response.upper():
                return "FAQ"
            if "CASUAL_CHAT" in response.upper():
                return "CASUAL_CHAT"
        return "NAME"


class HonoreesAgent(BaseAgent):
    """Agent 2: Checks the provided name against the official USF Honorees page."""
    def search(self, name: str) -> Dict[str, Any]:
        matches = search_honorees(name)
        if not matches:
            return {"found": False, "data": None}
        
        best = matches[0]
        profile = {
            "name": best.get("name", name),
            "college": best.get("college", ""),
            "past_awards": best.get("award", ""),
            "profile_url": best.get("profile_url", "")
        }
        if best.get("profile_id"):
            enriched = fetch_profile(best["profile_id"])
            if enriched:
                profile.update(enriched)
        return {"found": True, "data": profile}


class WebSearchAgent(BaseAgent):
    """Agent 3: Searches the web (LinkedIn, university profile) to gather missing context."""
    def augment_profile(self, name: str, existing_context: str) -> str:
        prompt = (
            f"Given the professor's name '{name}' and existing context: '{existing_context}', "
            "generate an optimal search query to find their academic profile or LinkedIn, focusing on USF."
        )
        # We can either ask LLM to generate the query, or use a static one.
        query = f"{name} USF University of South Florida Professor LinkedIn profile research"
        
        web_results = perform_web_search(query, max_results=3)
        
        summarize_prompt = (
            f"Professor Name: {name}\n\nSearch Results:\n{web_results}\n\n"
            "Summarize the professor's research interests, department, and career stage (early/mid/senior) based ONLY on these results."
        )
        summary = self.call_llm(
            "You are an academic researcher. Summarize the web profile accurately.",
            summarize_prompt
        )
        if "LLM error" in summary or "LLM not configured" in summary:
            return f"Raw Web Data:\n{web_results}"
        return summary


class RecommendationAgent(BaseAgent):
    """Agent 4: Recommends awards based on the synthesized full profile."""
    def recommend(self, full_profile: str, user_query: str, opportunities: List[Dict[str, str]], history: List[Dict[str, str]] = None) -> str:
        system = (
            "You are a helpful and polite assistant for USF faculty. "
            "If the user is just saying 'thank you', greeting you, or engaging in casual conversation, reply naturally, warmly, and concisely. DO NOT list or recommend awards again in this case.\n\n"
            "Otherwise, if the user wants recommendations or follows up about awards, your primary goal is to analyze the professor's precise 'Field of Study' and research expertise.\n"
            "Recommend the top 3-5 best-fitting external/internal awards. You MAY use the provided Available Awards list as a baseline, but you MUST also recommend extremely specific, prestigious external or society awards (e.g., IEEE, NCA, AAAI, ACS, AHA depending on the exact field) that perfectly fit their Field of Study!\n"
            "CRITICAL: Examine the professor's profile carefully. Do NOT recommend any award that they have already earned in the past. Exclude those entirely.\n"
            "State clearly *why* they fit this award based on their research OR department. Be encouraging.\n"
            "You MUST provide clickable HTML URLs (e.g., <a href='...'>Website</a>) for every award so the user can easily navigate to them.\n"
            "IMPORTANT: Do NOT use markdown asterisks (**) for formatting. Use standard HTML tags like <b>bold</b> or <ul><li>list</li></ul> if you need to structure your response."
        )
        
        opps_text = json.dumps(opportunities[:100], indent=2)
        user_input = (
            f"Professor Profile:\n{full_profile}\n\n"
            f"User's Message:\n{user_query}\n\n"
            f"Available Awards:\n{opps_text}\n"
        )
        
        return self.call_llm(system, user_input, history)


class MultiAgentOrchestrator:
    """Coordinates the 4 agents in a conversational state machine."""
    
    def __init__(self, use_llm: bool = True, llm_provider: str = "openai"):
        self.intake_agent = IntakeAgent(use_llm, llm_provider)
        self.faq_agent = FAQAgent(use_llm, llm_provider)
        self.honorees_agent = HonoreesAgent(use_llm, llm_provider)
        self.web_agent = WebSearchAgent(use_llm, llm_provider)
        self.recommendation_agent = RecommendationAgent(use_llm, llm_provider)
        
        self.user_name: Optional[str] = None
        self.honorees_data: Optional[Dict[str, Any]] = None
        self.web_data: Optional[str] = None
        self.opportunities = []
        
        self.messages: List[Dict[str, str]] = []

    def _ensure_opportunities(self):
        if not self.opportunities:
            # We use FALLBACK_OPPORTUNITIES to prevent Streamlit from hanging indefinitely
            # if the headless Playwright browser fails to initialize.
            self.opportunities = FALLBACK_OPPORTUNITIES

    def _build_full_profile(self) -> str:
        profile = []
        if self.honorees_data:
            profile.append(f"Honorees Page Profile:\n{json.dumps(self.honorees_data, indent=2)}")
        if self.web_data:
            profile.append(f"Web Search Findings:\n{self.web_data}")
        if not profile:
            return "No profile data successfully compiled yet."
        return "\n\n".join(profile)

    def process_message(self, user_message: str, callbacks: Dict[str, callable]) -> str:
        """
        Processes message and orchestrates multi-agent steps.
        callbacks is used to update the UI with agent status (e.g. spinner updates).
        """
        self._ensure_opportunities()
        self.messages.append({"role": "user", "content": user_message})

        def status_update(msg: str):
            if "status" in callbacks:
                callbacks["status"](msg)

        # Step 1: Intake Phase / Intent Routing
        status_update("Analyzing intent...")
        intent = self.intake_agent.classify_intent(user_message, self.messages[:-1])
        
        if intent == "FAQ":
            status_update("Agent 1 (FAQ): Consulting Knowledge Base...")
            reply = self.faq_agent.answer_faq(user_message, self.messages[:-1])
            self.messages.append({"role": "assistant", "content": reply})
            return reply
            
        if intent == "CASUAL_CHAT":
            # Just let the recommendation agent answer casually using context, or we can use FAQ agent.
            # Using recommendation agent is best because it can say "You're welcome!" warmly.
            status_update("Responding to chat...")
            if not self.user_name:
                reply = self.faq_agent.answer_faq(user_message, self.messages[:-1]) # use FAQ without profile
            else:
                reply = self.recommendation_agent.recommend(self._build_full_profile(), user_message, self.opportunities, self.messages[:-1])
            self.messages.append({"role": "assistant", "content": reply})
            return reply

        if not self.user_name:
            extracted_name = self.intake_agent.extract_name(user_message)
            
            # Fallback heuristic if LLM fails
            if not extracted_name and len(user_message.split()) <= 3:
                clean_msg = re.sub(r'[^a-zA-Z\s]', '', user_message.strip().lower())
                if clean_msg not in ["hi", "hello", "hey", "greetings", "hi there", "hello there"]:
                    extracted_name = user_message.strip()

            if not extracted_name:
                reply = "Hi! I am navigating a multi-agent system to find you the best awards. Could you please tell me your full name to start?"
                self.messages.append({"role": "assistant", "content": reply})
                return reply
            
            self.user_name = extracted_name
            
            status_update(f"Agent 2 (Honorees List): Searching USF records for '{self.user_name}'...")
            result = self.honorees_agent.search(self.user_name)
            if result["found"]:
                self.honorees_data = result["data"]
            
            status_update(f"Agent 3 (Web Search): Browsing the web context for '{self.user_name}'...")
            self.web_data = self.web_agent.augment_profile(
                name=self.user_name,
                existing_context=json.dumps(self.honorees_data) if self.honorees_data else "None"
            )

        # Step 4: Recommendation Phase
        status_update("Agent 4 (Recommendation): Finding the best matching awards...")
        full_prof = self._build_full_profile()
        
        reply = self.recommendation_agent.recommend(
            full_profile=full_prof,
            user_query=user_message,
            opportunities=self.opportunities,
            history=self.messages[:-1]
        )

        # Fallback if LLM is fully offline or recommendation failed
        if not reply or "LLM not configured" in reply or "LLM error" in reply:
            limit_msg = " (Rate Limit Exceeded - Please wait 60 seconds)" if "429" in reply or "quota" in reply.lower() else ""
            reply = f"I've gathered your contextual data, but the Recommendation LLM agent had trouble responding{limit_msg}. Here is the standard opportunities dump instead:\n" + json.dumps(self.opportunities[:5], indent=2)

        self.messages.append({"role": "assistant", "content": reply})
        return reply
