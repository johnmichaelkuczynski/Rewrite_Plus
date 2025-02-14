import os
import logging
from flask import Flask, render_template, request, jsonify, session
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.orm import DeclarativeBase
from ai_processor import process_text, chat_with_ai

# Configure logging
logging.basicConfig(level=logging.DEBUG)

class Base(DeclarativeBase):
    pass

db = SQLAlchemy(model_class=Base)
app = Flask(__name__)
app.secret_key = os.environ.get("SESSION_SECRET")

# Configure the database
app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get("DATABASE_URL")
app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {
    "pool_recycle": 300,
    "pool_pre_ping": True,
}

# Initialize database
db.init_app(app)

with app.app_context():
    import models
    db.create_all()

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

        try:
            result = process_text(text, action, complexity)
        except Exception as e:
            if "rate limit" in str(e).lower():
                return jsonify({'error': str(e)}), 429
            raise

        # Save to database
        entry = models.TextEntry(
            original_text=text,
            processed_text=result,
            action=action,
            complexity=complexity
        )
        db.session.add(entry)
        db.session.commit()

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

        try:
            response = chat_with_ai(message, context)
        except Exception as e:
            if "rate limit" in str(e).lower():
                return jsonify({'error': str(e)}), 429
            raise

        # Save to database
        chat_entry = models.ChatMessage(
            message=message,
            response=response,
            context=context
        )
        db.session.add(chat_entry)
        db.session.commit()

        return jsonify({'response': response})
    except Exception as e:
        logging.error(f"Error in chat: {str(e)}")
        return jsonify({'error': str(e)}), 500

@app.route('/history', methods=['GET'])
def get_history():
    try:
        text_entries = models.TextEntry.query.order_by(models.TextEntry.created_at.desc()).limit(10).all()
        chat_messages = models.ChatMessage.query.order_by(models.ChatMessage.created_at.desc()).limit(10).all()

        history = {
            'text_entries': [entry.to_dict() for entry in text_entries],
            'chat_messages': [msg.to_dict() for msg in chat_messages]
        }
        return jsonify(history)
    except Exception as e:
        logging.error(f"Error fetching history: {str(e)}")
        return jsonify({'error': str(e)}), 500