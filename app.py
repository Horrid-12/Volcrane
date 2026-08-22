import os
from datetime import datetime, timedelta
from flask import Flask, render_template, request
import requests

app = Flask(__name__)

@app.route('/', methods=['GET', 'POST'])
def index():
    repos = []
    error = None
    
    # Default form values
    form_data = {
        'topic': '',
        'language': '',
        'trend_type': 'dormant',
        'min_stars': '',
        'min_forks': ''
    }
    
    if request.method == 'POST':
        form_data['topic'] = request.form.get('topic', '')
        form_data['language'] = request.form.get('language', '')
        form_data['trend_type'] = request.form.get('trend_type', 'dormant')
        form_data['min_stars'] = request.form.get('min_stars', '')
        form_data['min_forks'] = request.form.get('min_forks', '')
        
        topic = form_data['topic'].strip()
        language = form_data['language'].strip()
        trend_type = form_data['trend_type']
        min_stars = form_data['min_stars'].strip()
        min_forks = form_data['min_forks'].strip()
        
        query_parts = []
        
        if topic:
            query_parts.append(f"topic:{topic}")
            
        if language:
            query_parts.append(f"language:{language}")
            
        if min_stars:
            query_parts.append(f"stars:>={min_stars}")
            
        if min_forks:
            query_parts.append(f"forks:>={min_forks}")
            
        # Calculate dates
        today = datetime.now()
        one_month_ago = (today - timedelta(days=30)).strftime('%Y-%m-%d')
        six_months_ago = (today - timedelta(days=180)).strftime('%Y-%m-%d')
        two_years_ago = (today - timedelta(days=730)).strftime('%Y-%m-%d')
        
        sort_by = "stars"
        order = "desc"
        
        # Apply trend filters
        if trend_type == 'trending':
            query_parts.append(f"pushed:>{one_month_ago}")
            query_parts.append("archived:false")
        elif trend_type == 'inactive':
            query_parts.append(f"pushed:<{six_months_ago}")
            query_parts.append("archived:false")
        elif trend_type == 'dormant':
            query_parts.append(f"pushed:<{two_years_ago}")
            query_parts.append("archived:false")
        elif trend_type == 'archived':
            query_parts.append("archived:true")
            
        # Ensure we have at least one valid search term to avoid GitHub API errors
        if not query_parts:
            query_parts.append("stars:>10")

        query = " ".join(query_parts)
        
        url = "https://api.github.com/search/repositories"
        params = {
            "q": query,
            "sort": sort_by,
            "order": order,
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
            
    return render_template('index.html', repos=repos, error=error, form_data=form_data)

if __name__ == '__main__':
    app.run(debug=True, port=5000)
