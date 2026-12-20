import os
from datetime import datetime, timedelta
from flask import Flask, render_template, request
import requests

app = Flask(__name__)

@app.route('/', methods=['GET', 'POST'])
def get_pagination_window(current_page, total_pages):
    if total_pages <= 7:
        return list(range(1, total_pages + 1))
    
    pages = [1]
    if current_page > 3:
        pages.append(None)
        
    start = max(2, current_page - 1)
    end = min(total_pages - 1, current_page + 1)
    
    if current_page <= 3:
        end = 4
    elif current_page >= total_pages - 2:
        start = total_pages - 3
        
    for p in range(start, end + 1):
        pages.append(p)
        
    if current_page < total_pages - 2:
        pages.append(None)
        
    pages.append(total_pages)
    return pages

@app.route('/', methods=['GET'])
def index():
    repos = []
    error = None
    total_count = 0
    total_pages = 0
    current_page = 1
    page_window = []
    search_performed = False
    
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
    if request.args:
        search_performed = True
        form_data['topic'] = request.args.get('topic', '')
        form_data['language'] = request.args.get('language', '')
        form_data['trend_type'] = request.args.get('trend_type', 'dormant')
        form_data['min_stars'] = request.args.get('min_stars', '')
        form_data['min_forks'] = request.args.get('min_forks', '')
        
        try:
            current_page = int(request.args.get('page', 1))
            if current_page < 1:
                current_page = 1
            if current_page > 34:
                current_page = 34
        except (ValueError, TypeError):
            current_page = 1
        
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
        
        per_page = 30
        url = "https://api.github.com/search/repositories"
        params = {
            "q": query,
            "sort": sort_by,
            "order": order,
            "per_page": 30,
            "per_page": per_page,
            "page": current_page,
            "total_page": total_pages,  
        }
        
        headers = {
            "Accept": "application/vnd.github.v3+json"
        }
        
        try:
            response = requests.get(url, params=params, headers=headers)
            response.raise_for_status()
            data = response.json()
            repos = data.get('items', [])
            total_count = data.get('total_count', 0)
            
            # GitHub Search API limits accessible results to the first 1,000 items
            max_accessible = min(total_count, 1000)
            total_pages = (max_accessible + per_page - 1) // per_page if max_accessible > 0 else 0
            if total_pages > 34:
                total_pages = 34
                
            if total_pages > 0 and current_page > total_pages:
                current_page = total_pages
                
            page_window = get_pagination_window(current_page, total_pages)
        except requests.HTTPError as e:
            if e.response is not None and e.response.status_code == 403:
                error = "GitHub API rate limit exceeded (unauthenticated limit is 10 search requests per minute). Please wait a minute and try again."
            elif e.response is not None and e.response.status_code == 422:
                error = "GitHub restricts search pagination to the first 1,000 results (up to page 34). Please refine your search criteria."
            else:
                error = f"Error fetching data from GitHub: {str(e)}"
        except requests.RequestException as e:
            error = f"Error fetching data from GitHub: {str(e)}"
            
    return render_template('index.html', repos=repos, error=error, form_data=form_data)
    return render_template(
        'index.html',
        repos=repos,
        error=error,
        form_data=form_data,
        total_count=total_count,
        total_pages=total_pages,
        current_page=current_page,
        page_window=page_window,
        search_performed=search_performed
    )

if __name__ == '__main__':
    app.run(debug=True, port=5000)
