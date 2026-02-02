# /// script
# requires-python = ">=3.12"
# dependencies = [
#     "beautifulsoup4>=4.14.3",
#     "httpx>=0.28.1",
#     "lxml>=6.0.2",
#     "openai>=2.16.0",
#     "playwright>=1.58.0",
#     "trafilatura>=2.0.0",
# ]
# ///
from browser_content_extractor import extract_text_from_url
from openai import OpenAI
from secrets import OPENAI_API_KEY

openAI = OpenAI(api_key=OPENAI_API_KEY)


def message_generator(url: str):
    messages = [
        {"role": "system", "content": "You are a helpful concise assistant. You might insert some humor if the situation allows."},
        {"role": "user", "content": "Summarize the content of the website that I will pass, while ignoring any ads or UI elements. The website content: " + extract_text_from_url(url=url)},
    ]

    return messages

def summary_generator(url: str):
    response = openAI.chat.completions.create(
        model="gpt-4.1-nano",
        messages=message_generator(url=url)
    )

    return response.choices[0].message.content


print(summary_generator(str(input("Please give a URL: "))))



# gemini = OpenAI(base_url=GEMINI_BASE_URL, api_key=google_api_key)

# response = gemini.chat.completions.create(model="gemini-2.5-flash-lite", messages=[{"role": "user", "content": "Tell me a fun fact"}])

# response.choices[0].message.content





# OLLAMA_BASE_URL = "http://localhost:11434/v1"

# ollama = OpenAI(base_url=OLLAMA_BASE_URL, api_key='ollama')

# response = ollama.chat.completions.create(model="deepseek-r1:1.5b", messages=[{"role": "user", "content": "Tell me a fun fact"}])

# response.choices[0].message.content