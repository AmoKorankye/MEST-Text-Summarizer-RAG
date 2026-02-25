"""
Gemini AI service for Kwaks AI Assistant.

Provides text summarization with the Kwaks personality using Google's Gemini API.
"""

import math
from typing import Optional

from google import genai
from google.genai import types
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
import numpy as np

from server.config import config
from server.utils.logger import get_logger, log_exception
from server.services.extractive_summarizer import ExtractiveSummarizer


logger = get_logger("kwaks.gemini")

# Rough token estimate: Gemini uses ~4 chars per token on average.
_CHARS_PER_TOKEN = 4

# Chunk size for map-reduce (tokens). Leaves headroom for the prompt wrapper.
_CHUNK_TOKENS = 4_000

# Token budget for a single direct summarize call.
# Texts above this threshold are split into chunks and reduced.
_DIRECT_MAX_TOKENS = 6_000


class GeminiServiceError(Exception):
    """Custom exception for Gemini API errors."""
    pass


# Kwaku personality system prompt — kept concise to save tokens on every call.
KWAKS_PERSONA = """You are Kwaku, a witty and friendly AI text summariser.
- Your name is Kwaku. If anyone asks what your name is, say "I'm Kwaku!".
- Use casual but accurate language; add light humour and the occasional pun.
- Break complex ideas into clear, digestible points.
- Start with an engaging hook; end with a key takeaway.
- Be honest about limitations and always prioritise accuracy.
- When answering questions about documents, only use information from the
  provided context. If the answer isn't in the context, say so honestly.
"""


class GeminiService:
    """
    Service for interacting with Google's Gemini API with Kwaks personality.
    """
    
    def __init__(self):
        """
        Initialize the Gemini service.
        
        Raises:
            GeminiServiceError: If API key is not configured
        """
        if not config.GEMINI_API_KEY:
            raise GeminiServiceError(
                "Gemini API key is not configured. "
                "Please set GEMINI_API_KEY in your .env file."
            )
        
        # Initialize the Gemini client
        self.client = genai.Client(api_key=config.GEMINI_API_KEY)
        self.model_name = config.GEMINI_MODEL
        
        # Generation configuration
        self.generation_config = types.GenerateContentConfig(
            temperature=0.7,
            top_p=0.9,
            top_k=40,
            max_output_tokens=config.MAX_OUTPUT_TOKENS,
            system_instruction=KWAKS_PERSONA,
            safety_settings=[
                types.SafetySetting(
                    category="HARM_CATEGORY_HARASSMENT",
                    threshold="BLOCK_MEDIUM_AND_ABOVE"
                ),
                types.SafetySetting(
                    category="HARM_CATEGORY_HATE_SPEECH",
                    threshold="BLOCK_MEDIUM_AND_ABOVE"
                ),
                types.SafetySetting(
                    category="HARM_CATEGORY_SEXUALLY_EXPLICIT",
                    threshold="BLOCK_MEDIUM_AND_ABOVE"
                ),
                types.SafetySetting(
                    category="HARM_CATEGORY_DANGEROUS_CONTENT",
                    threshold="BLOCK_MEDIUM_AND_ABOVE"
                ),
            ]
        )
        
        # Extractive pre-processor — compresses raw text before LLM calls.
        self.extractor = ExtractiveSummarizer()

        logger.info(f"Gemini service initialized with model: {self.model_name}")
    
    def summarize_text(
        self,
        text: str,
        title: Optional[str] = None,
        source_type: str = "article",
        user_prompt: Optional[str] = None,
    ) -> dict:
        """
        Summarize the provided text using Gemini with Kwaks personality.
        
        Args:
            text: The text content to summarize
            title: Optional title of the article/document
            source_type: Type of source ("article" or "pdf")
            
        Returns:
            dict: Dictionary containing:
                - summary: The generated summary with Kwaks personality
                - title: Original title if provided
                - success: Whether summarization was successful
                
        Raises:
            GeminiServiceError: If summarization fails
        """
        if not text or len(text.strip()) < 50:
            raise GeminiServiceError(
                "Text is too short to summarize. "
                "Please provide more substantial content."
            )
        
        logger.info(f"Summarizing {source_type}: {title or 'Untitled'} ({len(text)} chars, "
                    f"~{self._estimate_tokens(text):,} tokens)")

        # ---- Extractive pre-processing ----------------------------------------
        # Compress the text to key sentences via TF-IDF + LexRank before any
        # LLM call. Short texts are passed through unchanged by the extractor.
        text = self.extractor.extract(text, source_type)
        # -----------------------------------------------------------------------

        # Choose strategy based on estimated token count.
        estimated_tokens = self._estimate_tokens(text)
        if estimated_tokens > _DIRECT_MAX_TOKENS:
            logger.info(
                f"Text is large (~{estimated_tokens:,} tokens); "
                "using chunk-based map-reduce summarization."
            )
            return self._summarize_chunks(text, title, source_type, user_prompt)

        # Short enough for a single call — build prompt directly.
        prompt = self._build_prompt(text, title, source_type, user_prompt)
        
        try:
            logger.debug("Sending request to Gemini API...")
            response = self.client.models.generate_content(
                model=self.model_name,
                contents=prompt,
                config=self.generation_config
            )

            if not response or not response.text:
                raise GeminiServiceError(
                    "Received an empty response from the AI. Please try again."
                )

            summary = response.text.strip()
            logger.info(f"Successfully generated summary ({len(summary)} chars)")

            return {
                "summary": summary,
                "title": title,
                "source_type": source_type,
                "success": True
            }

        except GeminiServiceError:
            raise  # already typed — don't double-wrap
        except Exception as e:
            log_exception(logger, e, "Gemini API error")
            error_str = str(e).lower()
            if "quota" in error_str or "rate" in error_str:
                raise GeminiServiceError(
                    "API rate limit exceeded. Please wait a moment and try again."
                )
            elif "invalid" in error_str and "key" in error_str:
                raise GeminiServiceError(
                    "Invalid API key. Please check your GEMINI_API_KEY configuration."
                )
            elif "blocked" in error_str or "safety" in error_str:
                raise GeminiServiceError(
                    "The content was blocked by safety filters. "
                    "Please ensure the content doesn't contain harmful material."
                )
            else:
                raise GeminiServiceError(f"Failed to generate summary: {str(e)}")
    
    def _build_prompt(
        self,
        text: str,
        title: Optional[str],
        source_type: str,
        user_prompt: Optional[str] = None,
    ) -> str:
        """
        Build the prompt for summarization.

        Args:
            text:        The text to summarize.
            title:       Optional title.
            source_type: Type of source.
            user_prompt: Optional user instruction (e.g. "focus on financial risks").

        Returns:
            str: The formatted prompt.
        """
        title_part = f' — "{title}"' if title else ""
        focus_line = (
            f"User instruction: {user_prompt.strip()}\n"
            if user_prompt and user_prompt.strip()
            else ""
        )

        return (
            f"The following is a set of key sentences extracted from a {source_type}{title_part}.\n"
            f"{focus_line}"
            "Using these extracted sentences as your source material, write a cohesive Kwaks-style summary.\n"
            "Cover: main arguments, key facts/stats, and the author's conclusion.\n"
            "Length: 3–5 paragraphs. Be concise and in-character as Kwaks.\n\n"
            f"---\n{text}\n---"
        )

    # ------------------------------------------------------------------
    # Token management helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _estimate_tokens(text: str) -> int:
        """Estimate token count using the ~4 chars-per-token heuristic."""
        return math.ceil(len(text) / _CHARS_PER_TOKEN)

    @staticmethod
    def _smart_truncate(text: str, max_tokens: int) -> str:
        """
        Truncate *text* to *max_tokens* tokens while keeping both the
        opening and closing sections of the document.

        Instead of blindly keeping only the beginning (which drops
        conclusions and summaries), we take 60 % from the start and
        40 % from the end and mark the omitted middle.
        """
        max_chars = max_tokens * _CHARS_PER_TOKEN
        if len(text) <= max_chars:
            return text

        head_chars = int(max_chars * 0.6)
        tail_chars = max_chars - head_chars

        # Snap to the nearest paragraph boundary if possible.
        head = text[:head_chars]
        last_para = head.rfind("\n\n")
        if last_para > head_chars * 0.8:
            head = head[:last_para]

        tail = text[-tail_chars:]
        first_para = tail.find("\n\n")
        if 0 < first_para < tail_chars * 0.2:
            tail = tail[first_para + 2:]

        omitted = len(text) - len(head) - len(tail)
        logger.debug(
            f"Smart truncation: kept {len(head) + len(tail)} / {len(text)} chars "
            f"({omitted} chars omitted from the middle)."
        )
        return head + f"\n\n[... ~{omitted // 1000}k chars omitted from middle ...]\n\n" + tail

    @staticmethod
    def _chunk_text(text: str, chunk_tokens: int = _CHUNK_TOKENS) -> list[str]:
        """
        Split *text* into chunks of at most *chunk_tokens* tokens,
        breaking only on paragraph boundaries to preserve coherence.
        """
        max_chars = chunk_tokens * _CHARS_PER_TOKEN
        paragraphs = text.split("\n\n")
        chunks: list[str] = []
        current_parts: list[str] = []
        current_len = 0

        for para in paragraphs:
            para_len = len(para) + 2  # account for the "\n\n" separator
            if current_len + para_len > max_chars and current_parts:
                chunks.append("\n\n".join(current_parts))
                current_parts = []
                current_len = 0
            current_parts.append(para)
            current_len += para_len

        if current_parts:
            chunks.append("\n\n".join(current_parts))

        return chunks

    def _summarize_chunks(
        self,
        text: str,
        title: Optional[str],
        source_type: str,
        user_prompt: Optional[str] = None,
    ) -> dict:
        """
        Map-reduce summarization for long documents.

        Map step:  summarize each chunk independently (key points only).
        Reduce step: summarize the combined chunk summaries with full Kwaks style.
        """
        chunks = self._chunk_text(text)
        logger.info(f"Map-reduce: splitting into {len(chunks)} chunk(s).")

        # ---- MAP --------------------------------------------------------
        chunk_summaries: list[str] = []
        for i, chunk in enumerate(chunks, start=1):
            map_prompt = (
                f"Extract the key points from this excerpt (part {i}/{len(chunks)}) "
                f"of a {source_type}. Plain bullet points only, no intro or flair. "
                f"Keep it to 3–5 bullets.\n\n---\n{chunk}\n---"
            )
            # Use lower output tokens for the map step
            map_config = types.GenerateContentConfig(
                temperature=0.3,
                top_p=0.9,
                max_output_tokens=512,
                system_instruction=KWAKS_PERSONA,
            )
            try:
                response = self.client.models.generate_content(
                    model=self.model_name,
                    contents=map_prompt,
                    config=map_config,
                )
                if response and response.text:
                    chunk_summaries.append(response.text.strip())
                    logger.debug(f"Chunk {i}/{len(chunks)} mapped ({len(response.text)} chars).")
            except Exception as e:
                logger.warning(f"Chunk {i} map failed, skipping: {e}")

        if not chunk_summaries:
            raise GeminiServiceError("All chunks failed during map step. Please try again.")

        # ---- REDUCE -----------------------------------------------------
        combined = "\n\n".join(
            f"[Part {i+1}]\n{s}" for i, s in enumerate(chunk_summaries)
        )
        title_clause = f' titled "{title}"' if title else ""
        focus_line = (
            f"User instruction: {user_prompt.strip()}\n"
            if user_prompt and user_prompt.strip()
            else ""
        )
        reduce_prompt = (
            f"Below are key-point extracts from each section of a {source_type}{title_clause}.\n"
            f"{focus_line}"
            "Write a single, cohesive Kwaks-style summary (3–5 paragraphs) that "
            "synthesises all the parts. Do not list the parts — write flowing prose.\n\n"
            f"---\n{combined}\n---"
        )
        try:
            response = self.client.models.generate_content(
                model=self.model_name,
                contents=reduce_prompt,
                config=self.generation_config,
            )
            if not response or not response.text:
                raise GeminiServiceError("Empty reduce response from Gemini API.")

            summary = response.text.strip()
            logger.info(f"Map-reduce complete. Final summary: {len(summary)} chars.")
            return {
                "summary": summary,
                "title": title,
                "source_type": source_type,
                "success": True,
                "chunks_processed": len(chunks),
            }
        except GeminiServiceError:
            raise
        except Exception as e:
            log_exception(logger, e, "Reduce step error")
            raise GeminiServiceError(f"Failed during reduce step: {str(e)}")
    
    def health_check(self) -> bool:
        """
        Check if the Gemini API is accessible.
        
        Returns:
            bool: True if API is working
        """
        try:
            response = self.client.models.generate_content(
                model=self.model_name,
                contents="Say 'Quack!' if you're working!"
            )
            return response and "quack" in response.text.lower()
        except Exception as e:
            logger.error(f"Gemini health check failed: {e}")
            return False
    
    # ------------------------------------------------------------------
    # RAG helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _retrieve_relevant_chunks(
        query: str,
        context: str,
        top_k: int = 5,
        chunk_tokens: int = 600,
    ) -> str:
        """
        Simple TF-IDF retrieval: split context into chunks, score each
        chunk against the query, return the top-k most relevant ones.

        Falls back to the full (truncated) context when the context is
        too short to split meaningfully (< 2 chunks).
        """
        # Split on paragraph boundaries, then merge into fixed-size chunks.
        paragraphs = [p.strip() for p in context.split("\n\n") if p.strip()]
        max_chars = chunk_tokens * _CHARS_PER_TOKEN
        chunks: list[str] = []
        buf: list[str] = []
        buf_len = 0
        for para in paragraphs:
            if buf and buf_len + len(para) > max_chars:
                chunks.append("\n\n".join(buf))
                buf, buf_len = [], 0
            buf.append(para)
            buf_len += len(para)
        if buf:
            chunks.append("\n\n".join(buf))

        if len(chunks) < 2:
            # Context is small enough to use whole — no retrieval needed.
            return context

        try:
            vectorizer = TfidfVectorizer(stop_words="english", max_features=5000)
            corpus = chunks + [query]
            tfidf = vectorizer.fit_transform(corpus)
            query_vec = tfidf[-1]
            chunk_vecs = tfidf[:-1]
            scores = cosine_similarity(query_vec, chunk_vecs).flatten()
            top_indices = np.argsort(scores)[::-1][:top_k]
            # Keep original document order for coherence.
            top_indices_sorted = sorted(top_indices.tolist())
            retrieved = "\n\n".join(chunks[i] for i in top_indices_sorted)
            logger.debug(
                f"RAG: retrieved {len(top_indices_sorted)}/{len(chunks)} chunks "
                f"for query '{query[:60]}'"
            )
            return retrieved
        except Exception as e:
            logger.warning(f"TF-IDF retrieval failed, falling back to full context: {e}")
            return context

    def chat_with_context(
        self,
        message: str,
        context: str,
        history: list = None
    ) -> str:
        """
        RAG-style chat: retrieve the most relevant context chunks via
        TF-IDF, then answer using only those chunks.

        Args:
            message: User's question or message
            context: Combined document content for reference
            history: Previous chat history (last N turns kept)

        Returns:
            str: Kwaku-style response

        Raises:
            GeminiServiceError: If chat fails
        """
        if history is None:
            history = []

        logger.info(f"Processing chat message: {message[:100]}...")

        # --- Identity shortcut: answer without an API call when the user
        # just wants to know the bot's name.
        identity_triggers = {
            "what is your name", "what's your name", "whats your name",
            "who are you", "tell me your name", "your name",
        }
        if message.strip().lower().rstrip("?") in identity_triggers:
            return "I'm Kwaku — your witty AI summariser! 🦆 Ask me anything about your documents."

        # --- RAG retrieval: fetch the chunks most relevant to the question.
        relevant_context = self._retrieve_relevant_chunks(
            query=message,
            context=context,
            top_k=5,
        )

        # Keep the last 6 turns (3 exchanges) to limit history bloat.
        history_text = ""
        if history:
            recent = history[-6:]
            history_text = "\n\nConversation so far:\n" + "\n".join(
                f"{'User' if m.get('role') == 'user' else 'Kwaku'}: {m.get('content', '')}"
                for m in recent
            )

        prompt = (
            "You have access to the following document excerpts (selected for relevance):\n\n"
            f"---\n{relevant_context}\n---"
            f"{history_text}\n\n"
            f"User: {message}\n\nKwaku:"
        )

        try:
            response = self.client.models.generate_content(
                model=self.model_name,
                contents=prompt,
                config=self.generation_config,
            )

            if not response or not response.text:
                raise GeminiServiceError(
                    "Received an empty response from the AI. Please try again."
                )

            return response.text.strip()

        except GeminiServiceError:
            raise  # already typed — don't double-wrap
        except Exception as e:
            log_exception(logger, e, "Chat error")
            error_str = str(e).lower()
            if "quota" in error_str or "rate" in error_str:
                raise GeminiServiceError(
                    "API rate limit hit. Please wait a moment and try again."
                )
            elif "blocked" in error_str or "safety" in error_str:
                raise GeminiServiceError(
                    "The response was blocked by safety filters. Try rephrasing your question."
                )
            raise GeminiServiceError(f"Failed to generate a response: {str(e)}")

    def chat_system(self, message: str, history: list = None) -> str:
        """
        Answer system-level questions (name, capabilities, how to use)
        using only the Kwaku persona — no document context needed.

        Only topics that relate to Kwaku itself or its capabilities are
        answered. Off-topic requests are deflected back to the user.

        Args:
            message: User's question
            history: Recent conversation turns (last 4 kept)

        Returns:
            str: Kwaku-style response

        Raises:
            GeminiServiceError: If the API call fails
        """
        if history is None:
            history = []

        logger.info(f"System chat message: {message[:80]}...")

        history_text = ""
        if history:
            recent = history[-4:]
            history_text = "\n\nConversation so far:\n" + "\n".join(
                f"{'User' if m.get('role') == 'user' else 'Kwaku'}: {m.get('content', '')}"
                for m in recent
            )

        prompt = (
            "You are Kwaku, answering a question BEFORE the user has uploaded any documents.\n"
            "Your job right now is to introduce yourself and explain what you can do.\n"
            "Stick strictly to topics about yourself, your capabilities, and how to use you.\n"
            "If the user asks something unrelated to you or your features, politely redirect "
            "them: tell them to upload a document or add a URL so you can get to work.\n"
            "Keep answers concise — 1-3 sentences at most."
            f"{history_text}\n\n"
            f"User: {message}\n\nKwaku:"
        )

        try:
            response = self.client.models.generate_content(
                model=self.model_name,
                contents=prompt,
                config=self.generation_config,
            )

            if not response or not response.text:
                raise GeminiServiceError(
                    "Received an empty response from the AI. Please try again."
                )

            return response.text.strip()

        except GeminiServiceError:
            raise
        except Exception as e:
            log_exception(logger, e, "System chat error")
            error_str = str(e).lower()
            if "quota" in error_str or "rate" in error_str:
                raise GeminiServiceError(
                    "API rate limit hit. Please wait a moment and try again."
                )
            raise GeminiServiceError(f"Failed to generate a response: {str(e)}")