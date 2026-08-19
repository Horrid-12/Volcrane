# Dormant GitHub Project Finder (WIP)

> **Note:** This project is currently a Work in Progress (WIP).

A simple Python and Flask web application that interfaces with the GitHub REST API to surface abandoned or dormant open-source projects. This tool is designed for developers looking for open-source projects to fork, study, revive, or maintain.

## Features

- **Targeted Search**: Queries the GitHub Search API for repositories that:
  - Have between 10 and 500 stars (`stars:10..500`)
  - Have not been pushed to since January 1, 2024 (`pushed:<2024-01-01`)
  - Are not officially archived (`archived:false`)
- **Custom Filters**: Filter projects by predefined topics (e.g., Python, Machine Learning, Web) or search with your own custom keywords.
- **Minimalist UI**: A fast, responsive, dark monochrome interface without distractions.

## Tech Stack

- **Backend**: Python, Flask, `requests`
- **Frontend**: HTML, CSS (Vanilla)

## Local Setup

1. **Clone the repository**:
   ```bash
   git clone <your-repo-url>
   cd Volcrane
   ```

2. **Create a virtual environment**:
   ```bash
   python -m venv venv
   ```

3. **Activate the virtual environment**:
   - On **Windows**:
     ```bash
     .\venv\Scripts\activate
     ```
   - On **macOS/Linux**:
     ```bash
     source venv/bin/activate
     ```

4. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

5. **Run the app**:
   ```bash
   python app.py
   ```

6. **Open in browser**: Navigate to `http://127.0.0.1:5000/`.

## Roadmap / Future Enhancements
- Implement pagination to view beyond the first 30 results.
- Add GitHub Personal Access Token (PAT) support to increase API rate limits.
- Add granular filters for programming languages and open issue counts.

## License
MIT License
