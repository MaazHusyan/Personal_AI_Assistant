"""
Qwen Client - Integration with Qwen AI model.

Supports:
- Local Ollama runtime
- API-based inference
"""

import json
import requests
from typing import Optional, Any


class QwenClient:
    """
    Client for interacting with Qwen AI model.
    
    Default: Ollama local runtime (http://localhost:11434)
    """
    
    def __init__(self, config):
        self.config = config
        self.api_url = config.qwen_api_url
        self.model = config.qwen_model
        self.api_key = config.qwen_api_key
        
        # Detect if using Ollama (no API key required)
        self._is_ollama = "11434" in self.api_url
    
    def generate(
        self,
        prompt: str,
        system: Optional[str] = None,
        temperature: float = 0.3,
        max_tokens: int = 2048,
    ) -> str:
        """
        Generate a response from Qwen.
        
        Args:
            prompt: User prompt
            system: Optional system instruction
            temperature: Sampling temperature (lower = more deterministic)
            max_tokens: Maximum tokens to generate
            
        Returns:
            Generated text response
        """
        if self._is_ollama:
            return self._generate_ollama(prompt, system, temperature, max_tokens)
        else:
            return self._generate_api(prompt, system, temperature, max_tokens)
    
    def _generate_ollama(
        self,
        prompt: str,
        system: Optional[str],
        temperature: float,
        max_tokens: int,
    ) -> str:
        """Generate using local Ollama instance."""
        url = f"{self.api_url}/api/generate"
        
        payload = {
            "model": self.model,
            "prompt": prompt,
            "stream": False,
            "options": {
                "temperature": temperature,
                "num_predict": max_tokens,
            }
        }
        
        if system:
            payload["system"] = system
        
        try:
            response = requests.post(url, json=payload, timeout=120)
            response.raise_for_status()
            result = response.json()
            return result.get("response", "")
        except requests.exceptions.ConnectionError:
            # Fallback: Ollama not running, return mock response for development
            return self._mock_response(prompt)
        except Exception as e:
            raise RuntimeError(f"Qwen generation failed: {e}")
    
    def _generate_api(
        self,
        prompt: str,
        system: Optional[str],
        temperature: float,
        max_tokens: int,
    ) -> str:
        """Generate using Qwen API."""
        url = f"{self.api_url}/v1/chat/completions"
        
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        
        response = requests.post(url, json=payload, headers=headers, timeout=120)
        response.raise_for_status()
        result = response.json()
        return result["choices"][0]["message"]["content"]
    
    def extract_json(self, prompt: str, schema: dict) -> dict:
        """
        Generate a JSON response matching a schema.
        
        Args:
            prompt: User prompt
            schema: Expected JSON schema
            
        Returns:
            Parsed JSON dict
        """
        system = f"""You are a JSON generation assistant. 
Always respond with valid JSON matching this schema:
{json.dumps(schema, indent=2)}

Do not include any text outside the JSON object."""
        
        response = self.generate(prompt, system=system, temperature=0.1)
        
        # Extract JSON from response (handle markdown code blocks)
        response = response.strip()
        if response.startswith("```json"):
            response = response[7:]
        if response.startswith("```"):
            response = response[3:]
        if response.endswith("```"):
            response = response[:-3]
        
        try:
            return json.loads(response.strip())
        except json.JSONDecodeError as e:
            raise RuntimeError(f"Failed to parse JSON response: {e}")
    
    def _mock_response(self, prompt: str) -> str:
        """
        Mock response for development when Ollama is not available.
        
        In production, this should never be used.
        """
        return f"[Mock Qwen Response] Received prompt: {prompt[:100]}..."
    
    def health_check(self) -> bool:
        """Check if Qwen/Ollama is available."""
        try:
            if self._is_ollama:
                response = requests.get(f"{self.api_url}/api/tags", timeout=5)
                return response.status_code == 200
            else:
                response = requests.get(
                    f"{self.api_url}/health",
                    headers={"Authorization": f"Bearer {self.api_key}"},
                    timeout=5,
                )
                return response.status_code == 200
        except Exception:
            return False
