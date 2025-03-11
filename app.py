import os
import logging
from flask import Flask, render_template, request, jsonify, session
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.orm import DeclarativeBase
from ai_processor import process_text, chat_with_ai

# Configure logging
logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger(__name__)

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

# Initialize the app with the extension
db.init_app(app)

with app.app_context():
    import models  # noqa: F401
    db.create_all()

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/process', methods=['POST'])
def process():
    try:
        data = request.get_json()
        if not data or 'text' not in data:
            return jsonify({'error': 'No text provided'}), 400

        text = data['text']
        action = data.get('action', 'rewrite')
        sophistication = data.get('sophistication', '')
        length = data.get('length', '')
        maintain_length = data.get('maintain_length', False)
        author_style = data.get('author_style', '')

        logger.debug(f"Processing text with action: {action}, author_style: {author_style}")

        result = process_text(
            text=text,
            action=action,
            sophistication=sophistication,
            length=length,
            maintain_length=maintain_length,
            author_style=author_style
        )

        return jsonify({'result': result})
    except Exception as e:
        logger.error(f"Error in /process: {str(e)}")
        return jsonify({'error': str(e)}), 500

@app.route('/process_chunk', methods=['POST'])
def process_chunk_route():
    try:
        data = request.get_json()
        if not data:
            return jsonify({'error': 'No data provided'}), 400

        document_id = data.get('document_id')
        chunk_number = data.get('chunk_number')
        action = data.get('action', 'rewrite')
        sophistication = data.get('sophistication', '')
        length = data.get('length', '')
        author_style = data.get('author_style', '')

        # Get document and chunk
        document = models.TextEntry.query.get(document_id)
        if not document:
            return jsonify({'error': 'Document not found'}), 404

        chunk = models.DocumentChunk.query.filter_by(
            document_id=document_id,
            chunk_number=chunk_number
        ).first()
        if not chunk:
            return jsonify({'error': 'Chunk not found'}), 404

        # Process the chunk
        processed_text = process_text(
            text=chunk.original_chunk,
            action=action,
            sophistication=sophistication,
            length=length,
            author_style=author_style
        )

        # Update chunk
        chunk.processed_chunk = processed_text
        chunk.is_processed = True
        db.session.commit()

        return jsonify({
            'chunk': chunk.to_dict(),
            'total_chunks': document.total_chunks
        })

    except Exception as e:
        logger.error(f"Error in /process_chunk: {str(e)}")
        return jsonify({'error': str(e)}), 500

@app.route('/chat', methods=['POST'])
def chat():
    try:
        data = request.get_json()
        if not data or 'message' not in data:
            return jsonify({'error': 'No message provided'}), 400

        message = data['message']
        context = data.get('context', '')

        response = chat_with_ai(message, context)

        # Save chat message to database
        chat_message = models.ChatMessage(
            message=message,
            response=response,
            context=context
        )
        db.session.add(chat_message)
        db.session.commit()

        return jsonify({'response': response})
    except Exception as e:
        logger.error(f"Error in /chat: {str(e)}")
        return jsonify({'error': str(e)}), 500