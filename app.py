import os
import logging
from flask import Flask, render_template, request, jsonify, session
from ai_processor import process_text, chat_with_ai

# Configure logging
logging.basicConfig(level=logging.DEBUG)

app = Flask(__name__)
app.secret_key = os.environ.get("SESSION_SECRET")

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/process', methods=['POST'])
def process():
    try:
        data = request.get_json()
        text = data.get('text', '')
        action = data.get('action', '')
        complexity = data.get('complexity', 'normal')
        
        if not text:
            return jsonify({'error': 'No text provided'}), 400
            
        result = process_text(text, action, complexity)
        
        # Store in session history
        if 'history' not in session:
            session['history'] = []
        session['history'].append({
            'original': text,
            'processed': result,
            'action': action
        })
        
        return jsonify({'result': result})
    except Exception as e:
        logging.error(f"Error processing text: {str(e)}")
        return jsonify({'error': str(e)}), 500

@app.route('/chat', methods=['POST'])
def chat():
    try:
        data = request.get_json()
        message = data.get('message', '')
        context = data.get('context', '')
        
        if not message:
            return jsonify({'error': 'No message provided'}), 400
            
        response = chat_with_ai(message, context)
        return jsonify({'response': response})
    except Exception as e:
        logging.error(f"Error in chat: {str(e)}")
        return jsonify({'error': str(e)}), 500

@app.route('/history', methods=['GET'])
def get_history():
    return jsonify({'history': session.get('history', [])})
