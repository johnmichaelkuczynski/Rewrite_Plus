import os
import logging
from flask import Flask, render_template, request, jsonify, session, Response, stream_with_context
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.orm import DeclarativeBase
from ai_processor import process_text, process_text_stream, chat_with_ai, split_text, get_available_providers
from werkzeug.utils import secure_filename
import PyPDF2
from docx import Document
from PIL import Image
import pytesseract

# Configure logging
logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger(__name__)

class Base(DeclarativeBase):
    pass

db = SQLAlchemy(model_class=Base)
app = Flask(__name__)
app.secret_key = os.environ.get("SESSION_SECRET")

# Explicit secure cookie policy for auth sessions
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = bool(
    os.environ.get("REPLIT_DEV_DOMAIN") or os.environ.get("REPLIT_DEPLOYMENT")
)

# Configure the database
# Use the external Neon Postgres database (falls back to built-in DB if unset)
app.config["SQLALCHEMY_DATABASE_URI"] = (
    os.environ.get("NEON_DATABASE_URL") or os.environ.get("DATABASE_URL")
)
app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {
    "pool_recycle": 300,
    "pool_pre_ping": True,
}

# Configure upload settings
UPLOAD_FOLDER = 'uploads'
if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 300 * 1024 * 1024  # 300MB max file size

# Initialize the app with the extension
db.init_app(app)

with app.app_context():
    import models  # noqa: F401
    db.create_all()

# Register Google OAuth login (canonical auth flow port)
from google_auth import google_auth, current_user, google_enabled
app.register_blueprint(google_auth)

@app.route('/')
def index():
    providers = get_available_providers()
    user = current_user()
    return render_template('index.html', providers=providers,
                           user=user, google_login_enabled=google_enabled())

def clean_text(text):
    """Clean up text from encoding artifacts and normalize characters"""
    replacements = {
        '�': "'",  # Fix single quotes
        '"': '"',  # Fix double quotes
        '"': '"',  # Fix double quotes
        ''': "'",  # Fix single quotes
        ''': "'",  # Fix single quotes
        '–': '-',  # Fix en-dash
        '—': '-',  # Fix em-dash
        '\u2028': '\n',  # Line separator
        '\u2029': '\n',  # Paragraph separator
    }

    for old, new in replacements.items():
        text = text.replace(old, new)

    # Remove any remaining non-printable characters
    text = ''.join(char for char in text if char.isprintable() or char in ['\n', '\t', ' '])

    # Normalize whitespace while preserving paragraph structure
    lines = text.split('\n')
    cleaned_lines = [line.strip() for line in lines]
    text = '\n'.join(line for line in cleaned_lines if line)

    # Ensure consistent paragraph breaks
    text = '\n\n'.join(para.strip() for para in text.split('\n\n') if para.strip())

    return text

@app.route('/upload', methods=['POST'])
def upload_file():
    try:
        if 'file' not in request.files:
            return jsonify({'error': 'No file uploaded'}), 400

        file = request.files['file']
        if file.filename == '':
            return jsonify({'error': 'No file selected'}), 400

        filename = secure_filename(file.filename)
        file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(file_path)

        # Extract text based on file type
        text = ""
        file_ext = os.path.splitext(filename)[1].lower()

        try:
            if file_ext == '.pdf':
                with open(file_path, 'rb') as pdf_file:
                    pdf_reader = PyPDF2.PdfReader(pdf_file)
                    for page in pdf_reader.pages:
                        page_text = page.extract_text()
                        # Clean and preserve paragraph breaks
                        text += clean_text(page_text) + "\n\n"

            elif file_ext in ['.doc', '.docx']:
                doc = Document(file_path)
                paragraphs = []
                for para in doc.paragraphs:
                    if para.text.strip():  # Skip empty paragraphs
                        paragraphs.append(clean_text(para.text))
                text = '\n\n'.join(paragraphs)

            elif file_ext in ['.jpg', '.jpeg', '.png']:
                text = pytesseract.image_to_string(Image.open(file_path))
                # Clean up OCR output
                text = clean_text(text)

            else:
                return jsonify({'error': 'Unsupported file format'}), 400

            # Clean up the file after extraction
            os.remove(file_path)

            # Ensure consistent paragraph breaks
            text = '\n\n'.join(para.strip() for para in text.split('\n\n') if para.strip())

            # Split into chunks if text is large
            chunks = split_text(text)
            total_chunks = len(chunks)

            # Create document entry
            document = models.TextEntry(
                original_text=text,
                processed_text="",
                action="upload",
                complexity="",
                total_chunks=total_chunks
            )
            db.session.add(document)
            db.session.commit()

            # Create chunks
            for i, chunk_text in enumerate(chunks, 1):
                chunk = models.DocumentChunk(
                    document_id=document.id,
                    chunk_number=i,
                    original_chunk=chunk_text,
                    is_processed=False
                )
                db.session.add(chunk)
            db.session.commit()

            return jsonify({
                'document_id': document.id,
                'current_chunk': 1,
                'total_chunks': total_chunks,
                'text': text
            })

        except Exception as e:
            logger.error(f"Error processing file: {str(e)}")
            # Clean up on error
            if os.path.exists(file_path):
                os.remove(file_path)
            return jsonify({'error': f'Error processing file: {str(e)}'}), 500

    except Exception as e:
        logger.error(f"Error in upload: {str(e)}")
        return jsonify({'error': str(e)}), 500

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
        provider = data.get('provider', None)

        logger.debug(f"Processing text with action: {action}, author_style: {author_style}, provider: {provider}")

        if data.get('stream'):
            gen = process_text_stream(
                text=text,
                action=action,
                sophistication=sophistication,
                length=length,
                maintain_length=maintain_length,
                author_style=author_style,
                provider=provider
            )
            return Response(
                stream_with_context(gen),
                mimetype='text/plain; charset=utf-8',
                headers={'X-Accel-Buffering': 'no', 'Cache-Control': 'no-cache'}
            )

        result = process_text(
            text=text,
            action=action,
            sophistication=sophistication,
            length=length,
            maintain_length=maintain_length,
            author_style=author_style,
            provider=provider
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
        provider = data.get('provider', None)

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

        if data.get('stream'):
            chunk_id = chunk.id

            def generate():
                collected = []
                for piece in process_text_stream(
                    text=chunk.original_chunk,
                    action=action,
                    sophistication=sophistication,
                    length=length,
                    author_style=author_style,
                    provider=provider
                ):
                    collected.append(piece)
                    yield piece
                # Save the full result once streaming finishes
                try:
                    saved_chunk = models.DocumentChunk.query.get(chunk_id)
                    if saved_chunk:
                        saved_chunk.processed_chunk = ''.join(collected)
                        saved_chunk.is_processed = True
                        db.session.commit()
                except Exception as save_err:
                    logger.error(f"Failed to save streamed chunk: {save_err}")
                    db.session.rollback()

            return Response(
                stream_with_context(generate()),
                mimetype='text/plain; charset=utf-8',
                headers={'X-Accel-Buffering': 'no', 'Cache-Control': 'no-cache'}
            )

        # Process the chunk
        processed_text = process_text(
            text=chunk.original_chunk,
            action=action,
            sophistication=sophistication,
            length=length,
            author_style=author_style,
            provider=provider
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

@app.route('/get_chunk', methods=['POST'])
def get_chunk():
    try:
        data = request.get_json()
        if not data:
            return jsonify({'error': 'No data provided'}), 400

        document_id = data.get('document_id')
        chunk_number = data.get('chunk_number')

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

        return jsonify({
            'chunk': chunk.to_dict(),
            'total_chunks': document.total_chunks,
            'text': chunk.original_chunk
        })

    except Exception as e:
        logger.error(f"Error in /get_chunk: {str(e)}")
        return jsonify({'error': str(e)}), 500

@app.route('/chat', methods=['POST'])
def chat():
    try:
        data = request.get_json()
        if not data or 'message' not in data:
            return jsonify({'error': 'No message provided'}), 400

        message = data['message']
        context = data.get('context', '')
        provider = data.get('provider', None)

        response = chat_with_ai(message, context, provider=provider)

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