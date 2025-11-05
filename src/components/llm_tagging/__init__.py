"""
LLM Tagging Module

This module provides functionality for document classification and tagging using Large Language Models.
It includes domain classification, document tagging, and prompt management for both legal and financial documents.
"""

from .llm_client import LLMClientFactory
from .tagger import DocumentTagger
from .models import (
    LLMProvider,
    domain_result_model,
    tagging_result_model
)
from .prompts import Prompts

__all__ = [
    "LLMClientFactory",
    "DocumentTagger", 
    "LLMProvider",
    "domain_result_model",
    "tagging_result_model",
    "Prompts"
]
