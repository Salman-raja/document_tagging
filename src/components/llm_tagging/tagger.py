import os
import sys
import time
from langchain_core.prompts import PromptTemplate
from langchain_core.output_parsers import PydanticOutputParser
from .llm_client import LLMClientFactory
from .models import LLMProvider, domain_result_model, tagging_result_model
from .prompts import Prompts

# Handle imports for both direct execution and module import
try:
    from src.utils.logger import setup_logger
except ModuleNotFoundError:
    # Add parent directories to path for direct execution
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))
    from utils.logger import setup_logger

class DocumentTagger:
    def __init__(self, provider: LLMProvider, model_name: str, prompts: dict):
        self.llm_client_factory = LLMClientFactory(provider, model_name)
        self.prompts = prompts
        self.logger = setup_logger("document_tagger")
        
        try:
            self.llm = self.llm_client_factory.get_client()
            self.logger.info(f"LLM client initialized for model: {model_name}")
        except Exception as e:
            self.logger.critical(f"Failed to initialize LLM client on DocumentTagger init: {e}")
            raise RuntimeError("DocumentTagger could not initialize LLM client.") from e

    def get_domain_classification_prompt(self):
        return self.prompts["domain_classification_prompt"]

    def tagging_prompt(self, domain: str):
        domain = domain.lower()
        return self.prompts["financial_tagging_prompt"] if domain == "financial" else self.prompts["legal_tagging_prompt"]

    async def document_tagging(self, text_chunk: str):
        llm = self.llm
        # First LLM call - Domain Classification
        domain_prompt_text = self.get_domain_classification_prompt()
        parser_domain = PydanticOutputParser(pydantic_object=domain_result_model)

        start_time = time.time()
        prompt_template_domain = PromptTemplate(
            input_variables=["text_chunk", "domain_prompt_text"],
            template="{domain_prompt_text}\n\nClassify this document and add relevant tags:\n{text_chunk}"
        )
        chain_domain = prompt_template_domain | llm | parser_domain
        domain_result = await chain_domain.ainvoke({"text_chunk": text_chunk, "domain_prompt_text": domain_prompt_text})
        self.logger.info(f"Domain Result: {domain_result}")
        self.logger.info(f"domain_result.domain: {domain_result.domain}")

        # Second LLM call - Tagging based on domain
        tagging_prompt_text = self.tagging_prompt(domain_result.domain)


        parser_tagging = PydanticOutputParser(pydantic_object=tagging_result_model)

        prompt_template_tagging = PromptTemplate(
            input_variables=["text_chunk", "tagging_prompt_text"],
            template="{tagging_prompt_text}\n\nClassify this document and add relevant tags:\n{text_chunk}"
        )
        chain_tagging = prompt_template_tagging | llm | parser_tagging
        tagging_result = await chain_tagging.ainvoke({"text_chunk": text_chunk, "tagging_prompt_text": tagging_prompt_text})
        
        self.logger.info(f"Tagging Result: {tagging_result}")

        time_taken = time.time() - start_time
        self.logger.info(f"\nTotal Time taken: {time_taken} seconds")
        return tagging_result