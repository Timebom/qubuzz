import json
import logging
from typing import Any

from google import genai
from google.genai import types
from google.genai.types import GenerateContentResponse
from seri_utils import settings

# Local library

logger = logging.getLogger(__name__)

class AIService:
    def __init__(self, api_key: str | None = None) -> None:
        """Initialize AI service with Google Gemini API"""
        self.api_key = api_key or settings.gemini_api_key
        if not self.api_key:
            raise ValueError("Google Gemini API key is required")

        self.client = genai.Client(api_key=self.api_key)
        self.model = "gemini-2.5-flash"

    # if the google.generativeai fails to load then change to google.genai
    async def generate_content(self, prompt:str) -> GenerateContentResponse:
        response = self.client.models.generate_content(
            model=self.model,
            contents=prompt,
            config=types.GenerateContentConfig()
        )
        return response


    async def analyze_text(self, text: str, file_type: str = "text") -> dict[str, Any]:
        """Analyze text content and extract summary, key topics and insights"""
        try:
            prompt = f"""
            Analyze the following {file_type} content and provide:
            1. A comprehensive summary (2-3 paragraphs)
            2. Key topics and concepts (as a list)
            3. Important insights or takeaways
            4. Study questions or discussion points

            Please format your response as JSON with keys: summary, key_topics, insights, study_questions

            Content:
            {text[:100000]} # Limit text to avoid token limits
            """

            response = self.client.models.generate_content(
                model=self.model,
                contents=prompt,
                config=types.GenerateContentConfig()
            )

            # Try to parse JSON response
            try:
                result = json.loads(response.text.removeprefix("```json\n").removesuffix("```")) # type: ignore
            except json.JSONDecodeError:
                # Fallback if response isn't valid JSON
                result = {
                    "summary": response.text[:100000], # type: ignore
                    "key_topics": [],
                    "insights": ["Analysis completed"],
                    "study_questions": []
                }
            return result

        except Exception as e:
            logger.error(f"Error analyzing text: {str(e)}")
            return {
                "summary": "Analysis failed",
                "key_topics": [],
                "insights": [f"Error: {str(e)}"],
                "study_questions": []
            }

    async def prettify_notes(self, text: str, target_words: int = 250) -> str:
        """Prettify the notes context by formatting it nicely in plain text format"""
        max_chars = target_words * 6  # Approximate: 6 chars per word including spaces
        try:
            prompt = f"""
            Prettify the following notes context by formatting it in a clean, readable plain text way.
            Use structure like numbered lists, dashes for bullets, asterisks for emphasis, and line breaks for sections.
            Aim for approximately {target_words} words, but adjust as needed to preserve key information (less or more is fine).
            Keep the total output under {max_chars} characters:

            {text[:10000]}
            """

            response = self.client.models.generate_content(
                model=self.model,
                contents=prompt,
                config=types.GenerateContentConfig()
            )

            return response.text[:max_chars]  # type: ignore

        except Exception as e:
            logger.error(f"Error prettifying notes: {str(e)}")
            return "Notes prettification failed"

    async def generate_summary(self, text: str, max_length: int = 100000) -> str:
        """Generate a concise summary of the text"""
        try:
            prompt = f"""
            Create a concise summary of the following text in approximately {max_length} characters.
            Focus on the main points and key information:

            {text[:10000]}
            """

            response = self.client.models.generate_content(
                model=self.model,
                contents=prompt,
                config=types.GenerateContentConfig()
            )

            return response.text[:max_length] # type: ignore

        except Exception as e:
            logger.error(f"Error generating summary: {str(e)}")
            return "Summary generation failed"

    async def generate_topic_summary(self, topic: str, max_length: int = 10000) -> str:
        try:
            prompt = f"""
            I am learning about {topic} and need a detailed summary to help me understand it better. Please focus on [specific areas of focus, e.g., the key challenges, the main types of technology, or the ethical debates]. The summary should explain these concepts clearly and provide relevant examples to make them easy to grasp. The total output should be no more than {max_length} characters. Please provide the output in plain text only, without any markdown or formatting
            """

            response = self.client.models.generate_content(
                model=self.model,
                contents=prompt,
                config=types.GenerateContentConfig()
            )
            return response.text # type: ignore
        except Exception as e:
            logger.error(f"Error generating topic summary: {str(e)}")
            return "Summary generation failed"


    async def extract_key_topics(self, text: str) -> list[str]:
        """Extract key topics and concepts from text"""
        try:
            prompt = f"""
            Extract 5-10 key topics, concepts, or subjects from the following text.
            Return only a simple list of topics, one per line:

            {text[:10000]}
            """

            response = self.client.models.generate_content(
                model=self.model,
                contents=prompt,
                config=types.GenerateContentConfig()
            )

            topics = [topic.strip() for topic in response.text.split("\n") if topic.strip()] # type: ignore
            return topics[:10] # Limit to 10 topics

        except Exception as e:
            logger.error(f"Error extracting topics: {str(e)}")
            return []


    async def answer_question(self, question: str, context: str, chat_history: list[dict[str, Any]] | None = None) -> dict[str, Any]:
        """Answer a question based on the provided context and chat history"""
        try:
            # Build conversation context
            conversation_context = ""
            if chat_history:
                for msg in chat_history[-5:]: # Last 5 messages for context
                    role = "User" if msg["type"] == "user_question" else "Assistant"
                    conversation_context += f"{role}: {msg['content']}\n"

            prompt = f"""
            Based on the following context and conversation history, answer the user's question.
            Provide a helpful, accurate, and detailed response.

            Context:
            {context[:100000]}

            Conversation History:
            {conversation_context}

            User Question: {question}

            Answer:
            """

            response = self.client.models.generate_content(
                model=self.model,
                contents=prompt,
                config=types.GenerateContentConfig()
            )

            return {
                "answer": response.text,
                "confidence_score": 0.8, # Placeholder - Gemini doesn't provide confidence scores
                "tokens_used": len(prompt.split()) + len(response.text.split()) # type: ignore
            }

        except Exception as e:
            logger.error(f"Error answering question: {str(e)}")
            return {
                "answer": "I apologize, but I couldn't process your question at this time.",
                "confidence": 0.0,
                "tokens_used": 0
            }


    async def generate_study_notes(self, text: str, note_type: str = "summary") -> str:
        """Generate structured study notes from text"""
        try:
            if note_type == "outline":
                prompt = f"""
                Create a detailed outline format of study notes from the following content.
                Use hierarchical structure with main topics and sub-topics:

                {text[:100000]}
                """
            elif note_type == "flashcards":
                prompt = f"""
                Create flashcard-style Q&A from the following content.
                Format as "Q: [question]" followed by "A: [answer]":

                {text[:100000]}
                """
            elif note_type == "prettify":
                prompt = f"""
                Prettify the following notes context by formatting it in a clean, readable plain text way.
                Use structure like numbered lists, dashes for bullets, asterisks for emphasis, and line breaks for sections.
                Limit the output to up to 500 words, preserving key information:

                {text[:100000]}
                """
            else: # summary
                prompt = f"""
                Create comprehensive study notes from following content.
                Include key concepts, important details, and connections:

                {text[:100000]}
                """

            response = self.client.models.generate_content(
                model=self.model,
                contents=prompt,
                config=types.GenerateContentConfig()
            )

            return response.text # type: ignore

        except Exception as e:
            logger.error(f"Error generating study notes: {str(e)}")
            return "Failed to generate study notes"

    async def summarize_markdown(
        self,
        markdown_text: str,
        max_length: int = 100000,              # target character length for summary
        focus: str | None = None,           # optional: "key points", "main arguments", "technical details", etc.
        include_key_points: bool = True
    ) -> dict[str, Any]:
        """
        Summarize markdown content (typically from scraped web pages).

        Returns a structured summary optimized for readability after page content fetch.

        Output format:
        {
            "summary": "The concise summary text..." or None,
            "key_points": "[Point 1,Point 2,...]" or []   (if include_key_points=True)
        }
        """
        try:
            # Safety: limit input size to avoid token blowup / cost
            truncated_text = markdown_text[:100000]  # roughly 10-14k tokens max

            focus_instruction = ""
            if focus:
                focus_instruction = f"Focus especially on: {focus}. "

            prompt = f"""You are a document summarizer that outputs ONLY valid JSON.

            Task
            Analyze the markdown below and return a structured JSON object.
            Focus Topic\nPrioritize content related to{focus_instruction if focus_instruction else ''}

            Output Schema:
            {{
              "summary": "<rich markdown string>",
              "key_points": ["<concise insight>", "..."]
            }}

            Summary Rules:
            - Target length: ~{max_length} characters
            - Use rich markdown to mirror the source document's structure:
                - `###` headers to organize sections
                - **bold** for key terms and emphasis
                - `code` for technical terms, commands, or values
                - Tables for comparisons or structured data
                - Bullet lists for enumerations
                - `>` blockquotes for important callouts or definitions
                - Hyperlinks: preserve as [visible text](url) — only if the URL exists verbatim in the source; never fabricate links
            - Preserve all facts, dates, and figures exactly as stated — no external knowledge

            Key Points Rules:
            - 4–8 concise, standalone strings
            - Each point = one clear insight or fact
            - No bullet prefixes inside strings (e.g. use "X causes Y", not "- X causes Y")

            Source Document:
            {truncated_text}

            Critical:
            - Output ONLY the raw JSON object — no markdown fences, no intro text, no trailing commentary
            - Escape all inner quotes and newlines properly so the JSON is immediately parseable
            """

            response = await self.generate_content(prompt)

            try:
                result = json.loads(response.text.removeprefix("```json\n").removesuffix("```")) # type: ignore

                # Ensure we have the expected structure
                summary = result.get("summary", "#Summary generation incomplete").strip()
                key_points = result.get("key_points", [])

                # Enforce length
                if len(summary) > max_length * 1.5:
                    summary = summary[:max_length] + "..."
                if not include_key_points:
                    return {
                        "summary": summary
                    }
                return {
                    "summary": summary,
                    "key_points": key_points
                }

            except json.JSONDecodeError:
                logger.warning("AI summary response was not valid JSON — falling back to None")
                return {
                    "summary": None,
                    "key_points": []
                }

        except Exception as e:
            logger.error(f"Error in summarize_markdown: {str(e)}", exc_info=True)
            return {
                "summary": "Could not generate summary at this time.",
                "key_points": f"Error: {str(e)[:120]}"
            }

# Singleton instance
def get_ai_service() -> AIService:
    """Get AI Service singleton"""
    return AIService()

ai_service = get_ai_service()
