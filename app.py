import os
from flask import Flask, render_template, request
import requests

app = Flask(__name__)

@app.route('/', methods=['GET', 'POST'])
def index():
    repos = []
    error = None
    if request.method == 'POST':
        topic = request.form.get('topic')
        custom_topic = request.form.get('custom_topic')
        
        query_topic = custom_topic.strip() if custom_topic else topic
        
        if query_topic:
            # Construct GitHub API query
            # q={topic} pushed:<2024-01-01 stars:10..500 archived:false
            query = f"{query_topic} pushed:<2024-01-01 stars:10..500 archived:false"
            url = "https://api.github.com/search/repositories"
            params = {
                "q": query,
                "sort": "stars",
                "order": "desc",
                "per_page": 30
            }
            
            headers = {
                "Accept": "application/vnd.github.v3+json"
            }
            
            try:
                response = requests.get(url, params=params, headers=headers)
                response.raise_for_status()
                data = response.json()
                repos = data.get('items', [])
            except requests.RequestException as e:
                error = f"Error fetching data from GitHub: {str(e)}"
        else:
            error = "Please select or enter a topic."
            
    return render_template('index.html', repos=repos, error=error)

if __name__ == '__main__':
    app.run(debug=True, port=5000)
