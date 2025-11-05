import os
import sys
from dotenv import load_dotenv
from langchain.chat_models import init_chat_model
from .models import LLMProvider

# Handle imports for both direct execution and module import
try:
    from src.utils.logger import setup_logger
except ModuleNotFoundError:
    # Add parent directories to path for direct execution
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))
    from utils.logger import setup_logger

load_dotenv()

# Check if API key is missing

factory_logger = setup_logger("llm_client_factory")

class LLMClientFactory:
    def __init__(self, provider: LLMProvider, model_name: str):
        if not isinstance(provider, LLMProvider):
            # This is a configuration error, we can log it but raising is better
            factory_logger.error(f"Invalid provider type passed: {type(provider)}")

            raise TypeError("Provider must be an instance of LLMProvider Enum")

        self.provider = provider
        self.model_name = model_name
        self.factory_logger = factory_logger

    def get_client(self):
        """
        Initializes and returns an LLM client.
        Raises ValueError for configuration errors.
        """
        self.factory_logger.info(f"Attempting to initialize client for provider: {self.provider.value}")
        
        api_key = None
        
        if self.provider == LLMProvider.OPENAI:
            api_key = os.getenv("OPENAI_API_KEY")
            if not api_key:
                self.factory_logger.error("OPENAI_API_KEY environment variable is missing.")
                raise ValueError("OPENAI_API_KEY environment variable not set.")
        
        elif self.provider == LLMProvider.ANTHROPIC:
            api_key = os.getenv("ANTHROPIC_API_KEY")
            if not api_key:
                self.factory_logger.error("ANTHROPIC_API_KEY environment variable is missing.")
                raise ValueError("ANTHROPIC_API_KEY environment variable not set.")
        
        model_identifier = f"{self.provider.value}:{self.model_name.lower()}"
        
        try:
            # Assuming 'init_chat_model' is a function that returns the client
            # from your_module import init_chat_model 
            llm = init_chat_model(model=model_identifier, api_key=api_key) 
            self.factory_logger.info(f"Successfully initialized model: {model_identifier}")
            return llm
        except Exception as e:
            # Log the full exception traceback for internal debugging
            self.factory_logger.exception(f"Failed to initialize chat model for {model_identifier}.")
            # Then raise a clean exception for the API framework to handle
            raise RuntimeError(f"Failed to initialize chat model for provider {self.provider.value}.")


