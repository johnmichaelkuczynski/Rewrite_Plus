import os
import logging
from flask import Flask, render_template, request, jsonify, session
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.orm import DeclarativeBase
from werkzeug.utils import secure_filename
import PyPDF2
from docx import Document
from ai_processor import process_text, chat_with_ai, split_text
from PIL import Image
import pytesseract
import io
import base64
from web_scraper import get_author_content # Added import

# Configure logging
logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger(__name__)

UPLOAD_FOLDER = 'uploads'
ALLOWED_EXTENSIONS = {'pdf', 'doc', 'docx', 'jpg', 'jpeg', 'png'}
CHUNK_SIZE = 500  # Average words per chunk, approximately 1-2 pages

# Create uploads directory if it doesn't exist
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

class Base(DeclarativeBase):
    pass

db = SQLAlchemy(model_class=Base)
app = Flask(__name__)
app.secret_key = os.environ.get("SESSION_SECRET")
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 300 * 1024 * 1024
app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get("DATABASE_URL")
app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {
    "pool_recycle": 300,
    "pool_pre_ping": True,
}

db.init_app(app)

with app.app_context():
    import models
    db.create_all()

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def chunk_text(text):
    """Split text into manageable chunks by paragraphs"""
    paragraphs = text.split('\n\n')
    chunks = []
    current_chunk = []
    current_size = 0

    for paragraph in paragraphs:
        words = len(paragraph.split())
        # Create a new chunk if adding this paragraph would exceed the limit
        if current_size + words > CHUNK_SIZE and current_chunk:
            chunks.append('\n\n'.join(current_chunk))
            current_chunk = [paragraph]
            current_size = words
        else:
            current_chunk.append(paragraph)
            current_size += words

    # Add the last chunk if there's anything left
    if current_chunk:
        chunks.append('\n\n'.join(current_chunk))

    # If no chunks were created, treat the entire text as one chunk
    return chunks if chunks else [text]

def extract_text_from_pdf(file_path):
    """Extract text from PDF with better error handling"""
    text = []
    try:
        logger.debug(f"Starting PDF extraction from {file_path}")
        with open(file_path, 'rb') as file:
            pdf_reader = PyPDF2.PdfReader(file)
            for page_num, page in enumerate(pdf_reader.pages, 1):
                try:
                    page_text = page.extract_text()
                    if page_text:
                        text.append(page_text)
                    else:
                        logger.warning(f"No text extracted from page {page_num}")
                except Exception as page_error:
                    logger.error(f"Error extracting text from page {page_num}: {str(page_error)}")
                    continue

        if not text:
            raise ValueError("No text could be extracted from the PDF")

        return '\n\n'.join(text)
    except Exception as e:
        logger.error(f"Error in PDF extraction: {str(e)}")
        raise ValueError(f"Could not extract text from PDF: {str(e)}")

def extract_text_from_docx(file_path):
    doc = Document(file_path)
    return '\n\n'.join([paragraph.text for paragraph in doc.paragraphs if paragraph.text.strip()])

def extract_text_from_image(image_path):
    """Extract text from an image using OCR"""
    try:
        image = Image.open(image_path)
        if image.mode != 'RGB':
            image = image.convert('RGB')
        text = pytesseract.image_to_string(image)
        return text.strip()
    except Exception as e:
        logger.error(f"Error extracting text from image: {str(e)}")
        raise

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/upload', methods=['POST'])
def upload_file():
    try:
        if 'file' not in request.files:
            return jsonify({'error': 'No file provided'}), 400

        file = request.files['file']
        if file.filename == '':
            return jsonify({'error': 'No file selected'}), 400

        if not allowed_file(file.filename):
            return jsonify({'error': 'File type not supported'}), 400

        filename = secure_filename(file.filename)
        file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(file_path)

        try:
            # Extract text based on file type
            if filename.lower().endswith('.pdf'):
                text = extract_text_from_pdf(file_path)
            elif filename.lower().endswith(('.doc', '.docx')):
                text = extract_text_from_docx(file_path)
            elif filename.lower().endswith(('.jpg', '.jpeg', '.png')):
                text = extract_text_from_image(file_path)
            else:
                return jsonify({'error': 'Unsupported file format'}), 400

            # Split text into chunks using the new chunking function
            chunks = chunk_text(text)
            if not chunks:
                return jsonify({'error': 'No text could be extracted'}), 400

            logger.debug(f"Created {len(chunks)} chunks from the text")

            # Create text entry and chunks
            text_entry = models.TextEntry(
                original_text=text,
                processed_text="",  # Will be built from chunks
                action="rewrite",
                complexity="default",
                total_chunks=len(chunks)
            )
            db.session.add(text_entry)
            db.session.flush()

            # Create chunks
            for i, chunk in enumerate(chunks, 1):
                doc_chunk = models.DocumentChunk(
                    document_id=text_entry.id,
                    chunk_number=i,
                    original_chunk=chunk,
                    processed_chunk=""
                )
                db.session.add(doc_chunk)

            db.session.commit()

            # Store document ID in session
            session['current_document_id'] = text_entry.id
            session['current_chunk'] = 1

            logger.debug(f"First chunk size: {len(chunks[0])} characters")

            # Return first chunk
            return jsonify({
                'text': chunks[0],  # Send only the first chunk
                'document_id': text_entry.id,
                'total_chunks': len(chunks),
                'current_chunk': 1
            })

        except Exception as e:
            logger.error(f"Error processing file: {str(e)}")
            return jsonify({'error': f'Error processing file: {str(e)}'}), 500
        finally:
            if os.path.exists(file_path):
                os.remove(file_path)

    except Exception as e:
        logger.error(f"Error in file upload: {str(e)}")
        return jsonify({'error': str(e)}), 500

@app.route('/get_chunk', methods=['POST'])
def get_chunk():
    try:
        data = request.get_json()
        document_id = data.get('document_id') or session.get('current_document_id')
        chunk_number = data.get('chunk_number') or session.get('current_chunk', 1)

        if not document_id:
            return jsonify({'error': 'No document selected'}), 400

        chunk = models.DocumentChunk.query.filter_by(
            document_id=document_id,
            chunk_number=chunk_number
        ).first()

        if not chunk:
            return jsonify({'error': 'Chunk not found'}), 404

        # Update session
        session['current_document_id'] = document_id
        session['current_chunk'] = chunk_number

        return jsonify({
            'chunk': chunk.to_dict(),
            'total_chunks': chunk.document.total_chunks
        })

    except Exception as e:
        logger.error(f"Error getting chunk: {str(e)}")
        return jsonify({'error': str(e)}), 500

@app.route('/process_chunk', methods=['POST'])
def process_chunk():
    try:
        data = request.get_json()
        document_id = data.get('document_id')
        chunk_number = data.get('chunk_number')
        action = data.get('action', 'rewrite')
        sophistication = data.get('sophistication', 'normal')
        length = data.get('length', '')

        if not document_id or not chunk_number:
            return jsonify({'error': 'Missing document_id or chunk_number'}), 400

        chunk = models.DocumentChunk.query.filter_by(
            document_id=document_id,
            chunk_number=chunk_number
        ).first()

        if not chunk:
            return jsonify({'error': 'Chunk not found'}), 404

        # Process the chunk
        processed_text = process_text(
            chunk.original_chunk,
            action,
            sophistication,
            length
        )

        # Update chunk
        chunk.processed_chunk = processed_text
        chunk.is_processed = True
        db.session.commit()

        return jsonify({
            'chunk': chunk.to_dict(),
            'total_chunks': chunk.document.total_chunks
        })

    except Exception as e:
        logger.error(f"Error processing chunk: {str(e)}")
        return jsonify({'error': str(e)}), 500

@app.route('/process', methods=['POST'])
def process():
    try:
        data = request.get_json()
        text = data.get('text', '')
        action = data.get('action', '')
        sophistication = data.get('sophistication', 'normal')
        length = data.get('length', '')
        author_style = data.get('author_style', '')  # New parameter

        if not text:
            return jsonify({'error': 'No text provided'}), 400

        logger.debug(f"Processing text with action: {action}, sophistication: {sophistication}, length: {length}, author_style: {author_style}")
        result = process_text(text, action, sophistication, length, author_style=author_style)

        # Save to database
        entry = models.TextEntry(
            original_text=text,
            processed_text=result,
            action=action,
            complexity=sophistication if not author_style else f"Style of {author_style}"
        )
        db.session.add(entry)
        db.session.commit()

        return jsonify({'result': result})
    except Exception as e:
        logger.error(f"Error in /process: {str(e)}")
        return jsonify({'error': str(e)}), 500

@app.route('/chat', methods=['POST'])
def chat():
    try:
        data = request.get_json()
        message = data.get('message', '')
        context = data.get('context', '')

        if not message:
            return jsonify({'error': 'No message provided'}), 400

        logger.debug("Processing chat message")
        response = chat_with_ai(message, context)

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
        logger.error(f"Error in /chat: {str(e)}")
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
        logger.error(f"Error fetching history: {str(e)}")
        return jsonify({'error': str(e)}), 500

@app.route('/extract_text', methods=['POST'])
def extract_text():
    try:
        data = request.get_json()
        image_data = data.get('image_data', '')

        if not image_data:
            return jsonify({'error': 'No image data provided'}), 400

        # Save image data to a temporary file
        temp_path = os.path.join(app.config['UPLOAD_FOLDER'], 'temp_image.png')
        try:
            image_bytes = base64.b64decode(image_data)
            image = Image.open(io.BytesIO(image_bytes))
            image.save(temp_path)
            extracted_text = extract_text_from_image(temp_path)
            return jsonify({'text': extracted_text})
        except Exception as e:
            logger.error(f"Error extracting text: {str(e)}")
            return jsonify({'error': 'Error extracting text from image'}), 500
        finally:
            # Clean up temporary file
            if os.path.exists(temp_path):
                os.remove(temp_path)

    except Exception as e:
        logger.error(f"Error in text extraction: {str(e)}")
        return jsonify({'error': str(e)}), 500

@app.route('/fetch_author_content', methods=['POST'])
def fetch_author_content():
    try:
        data = request.get_json()
        author = data.get('author', '').strip()

        if not author:
            return jsonify({'error': 'No author name provided'}), 400

        logger.debug(f"Fetching content for author: {author}")
        result = get_author_content(author)

        return jsonify({
            'content': result['content'],
            'is_copyrighted': result['is_copyrighted'],
            'message': result['message']
        })
    except Exception as e:
        logger.error(f"Error in fetch_author_content: {str(e)}")
        return jsonify({'error': str(e)}), 500