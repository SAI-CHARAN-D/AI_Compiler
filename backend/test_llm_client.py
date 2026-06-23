"""Unit test for the LLM Client JSON retry loop.

Simulates a bad JSON first response followed by a successful second response
to verify the single-retry logic and token accumulation.
"""

import os
import unittest
from unittest.mock import MagicMock, patch
from backend.llm.client import call_json


class TestLLMClient(unittest.TestCase):

    @patch("google.generativeai.GenerativeModel")
    @patch("google.generativeai.configure")
    def test_json_retry_loop(self, mock_configure, mock_model_class):
        # Set dummy env variable to bypass short-circuit check
        os.environ["GEMINI_API_KEY"] = "dummy_key"
        
        # 1. Construct Mock responses
        # Mock usage metadata
        mock_usage_1 = MagicMock()
        mock_usage_1.prompt_token_count = 15
        mock_usage_1.candidates_token_count = 20

        mock_usage_2 = MagicMock()
        mock_usage_2.prompt_token_count = 25
        mock_usage_2.candidates_token_count = 30

        # First response: Invalid JSON
        mock_response_1 = MagicMock()
        mock_response_1.text = '{"invalid_json": '
        mock_response_1.usage_metadata = mock_usage_1

        # Second response: Valid JSON
        mock_response_2 = MagicMock()
        mock_response_2.text = '{"status": "success", "repaired": true}'
        mock_response_2.usage_metadata = mock_usage_2

        # 2. Mock model instance generate_content
        mock_model_instance = MagicMock()
        mock_model_instance.generate_content.side_effect = [
            mock_response_1,  # First call (fails JSON load)
            mock_response_2   # Second call (success)
        ]
        
        # Make the mock class instantiate our mock model instance
        mock_model_class.return_value = mock_model_instance

        # 3. Call the function
        result, retries, token_counts = call_json(
            system_prompt="Test System",
            user_prompt="Test User",
            schema_hint="{'status': str}"
        )

        # 4. Assertions
        # Expect successful parse of the second response
        self.assertEqual(result, {"status": "success", "repaired": True})
        self.assertEqual(retries, 1)
        
        # Token counts should be cumulative:
        # input: 15 + 25 = 40
        # output: 20 + 30 = 50
        self.assertEqual(token_counts["input_tokens"], 40)
        self.assertEqual(token_counts["output_tokens"], 50)
        
        # Enforce that configure and generate_content were called appropriately
        mock_configure.assert_called_once_with(api_key="dummy_key")
        self.assertEqual(mock_model_instance.generate_content.call_count, 2)


if __name__ == "__main__":
    unittest.main()
