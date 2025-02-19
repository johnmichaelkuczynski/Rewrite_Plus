document.addEventListener('DOMContentLoaded', function() {
    const inputText = document.getElementById('inputText');
    const outputText = document.getElementById('outputText');
    const chatInput = document.getElementById('chatInput');
    const chatOutput = document.getElementById('chatOutput');
    const loadingSpinner = document.getElementById('loadingSpinner');
    const cacheMessage = document.getElementById('cacheMessage');
    const dropZone = document.getElementById('dropZone');
    const fileInput = document.getElementById('fileInput');
    const sophisticationInput = document.getElementById('sophisticationInput');
    const sophisticationSlider = document.getElementById('sophisticationSlider');
    const outputLength = document.getElementById('outputLength');

    // Define sophistication levels globally
    const sophisticationLevels = [
        "12-year-old", "middle school", "freshman in high school",
        "junior in high school", "senior in high school", "freshman in college",
        "junior in college", "college graduate", "master's student", "PhD"
    ];

    // Handle paste events to preserve formatting
    inputText.addEventListener('paste', function(e) {
        e.preventDefault();
        const text = e.clipboardData.getData('text/plain');
        // Normalize line endings and ensure proper spacing
        const formattedText = text
            .replace(/\r\n/g, '\n')  // Normalize line endings
            .replace(/\n{3,}/g, '\n\n')  // Replace multiple line breaks with double line breaks
            .replace(/([.!?])\s*(?=\S)/g, '$1\n'); // Add line break after sentences

        // Insert at cursor position or replace selection
        const start = this.selectionStart;
        const end = this.selectionEnd;
        this.value = this.value.substring(0, start) + formattedText + this.value.substring(end);
        // Move cursor to end of pasted text
        this.selectionStart = this.selectionEnd = start + formattedText.length;
    });

    // Preserve tab key functionality for indentation
    inputText.addEventListener('keydown', function(e) {
        if (e.key === 'Tab') {
            e.preventDefault();
            const start = this.selectionStart;
            const end = this.selectionEnd;
            this.value = this.value.substring(0, start) + '    ' + this.value.substring(end);
            this.selectionStart = this.selectionEnd = start + 4;
        }
    });

    // Add clear button functionality for both input and output
    document.getElementById('clearInputBtn').addEventListener('click', function() {
        inputText.value = '';
        inputText.focus();
    });

    document.getElementById('clearOutputBtn').addEventListener('click', function() {
        outputText.value = '';
        outputText.focus();
    });

    document.getElementById('clearChatBtn').addEventListener('click', function() {
        chatOutput.value = '';
        chatOutput.focus();
    });

    function showMessage(element, message, duration = 5000) {
        element.textContent = message;
        element.style.display = 'block';
        element.classList.add('show');
        setTimeout(() => {
            element.classList.remove('show');
            setTimeout(() => {
                element.style.display = 'none';
            }, 300);
        }, duration);
    }

    function showError(message) {
        const errorDiv = document.getElementById('errorMessage');
        showMessage(errorDiv, message);
    }

    function showCacheMessage() {
        showMessage(cacheMessage, 'Using cached result to reduce API usage', 3000);
    }

    // Sophistication level handling
    sophisticationSlider.addEventListener('input', function() {
        const value = this.value;
        sophisticationInput.value = sophisticationLevels[value - 1];
    });

    // Drag and Drop handlers
    dropZone.addEventListener('click', () => fileInput.click());

    dropZone.addEventListener('dragover', (e) => {
        e.preventDefault();
        dropZone.classList.add('dragover');
    });

    dropZone.addEventListener('dragleave', () => {
        dropZone.classList.remove('dragover');
    });

    dropZone.addEventListener('drop', (e) => {
        e.preventDefault();
        dropZone.classList.remove('dragover');
        const file = e.dataTransfer.files[0];
        handleFileUpload(file);
    });

    fileInput.addEventListener('change', (e) => {
        const file = e.target.files[0];
        handleFileUpload(file);
    });

    // Add file type validation
    async function handleFileUpload(file) {
        if (!file) {
            showError('Please select a file to upload');
            return;
        }

        const allowedTypes = ['.pdf', '.doc', '.docx', '.jpg', '.jpeg', '.png'];
        const fileExtension = '.' + file.name.split('.').pop().toLowerCase();

        if (!allowedTypes.includes(fileExtension)) {
            showError('File type not supported. Please upload PDF, Word documents, or images (JPG/PNG) only.');
            return;
        }

        // Check file size (300MB = 300 * 1024 * 1024 bytes)
        if (file.size > 300 * 1024 * 1024) {
            showError('File is too large. Maximum file size is 300MB.');
            return;
        }

        const formData = new FormData();
        formData.append('file', file);

        try {
            loadingSpinner.style.display = 'block';
            const response = await fetch('/upload', {
                method: 'POST',
                body: formData
            });

            if (!response.ok) {
                if (response.status === 413) {
                    showError('File is too large. Maximum file size is 300MB.');
                    return;
                }
                throw new Error(`HTTP error! status: ${response.status}`);
            }

            const data = await response.json();
            if (data.error) {
                showError(data.error);
                return;
            }

            inputText.value = data.text;
        } catch (error) {
            showError('Error uploading file. Please try again.');
            console.error('Upload error:', error);
        } finally {
            loadingSpinner.style.display = 'none';
            fileInput.value = ''; // Reset file input
        }
    }

    async function processText(action, authorStyle = '') {
        try {
            if (!inputText.value.trim()) {
                showError('Please enter some text to process');
                return;
            }

            loadingSpinner.style.display = 'block';
            const sophisticationLevel = sophisticationInput.value || sophisticationLevels[sophisticationSlider.value - 1];
            const length = outputLength.value;

            const response = await fetch('/process', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify({
                    text: inputText.value,
                    action: action,
                    sophistication: sophisticationLevel,
                    length: length,
                    author_style: authorStyle
                })
            });

            const data = await response.json();

            if (data.error) {
                showError(data.error);
                return;
            }

            if (data.cached) {
                showCacheMessage();
            }

            outputText.value = data.result;
        } catch (error) {
            showError('An error occurred. Please try again later.');
        } finally {
            loadingSpinner.style.display = 'none';
        }
    }

    async function sendChatMessage() {
        try {
            const message = chatInput.value;
            if (!message.trim()) {
                showError('Please enter a message');
                return;
            }

            loadingSpinner.style.display = 'block';

            const response = await fetch('/chat', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify({
                    message: message,
                    context: inputText.value
                })
            });

            const data = await response.json();

            if (data.error) {
                if (data.error.includes('rate limit') || data.error.includes('Rate limit')) {
                    showError('The system is currently busy. Please wait a moment before trying again.');
                } else {
                    showError(data.error);
                }
                return;
            }

            if (data.cached) {
                showCacheMessage();
            }

            chatOutput.value += `\nYou: ${message}\nAI: ${data.response}\n`;
            chatInput.value = '';

            // Auto-scroll to the bottom of chat
            chatOutput.scrollTop = chatOutput.scrollHeight;
        } catch (error) {
            showError('An error occurred while sending the message. Please try again later.');
        } finally {
            loadingSpinner.style.display = 'none';
        }
    }

    function downloadText() {
        const text = outputText.value;
        if (!text.trim()) {
            showError('No text to download');
            return;
        }
        const blob = new Blob([text], { type: 'text/plain' });
        const url = window.URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = 'processed_text.txt';
        a.click();
        window.URL.revokeObjectURL(url);
    }

    // Add extract text functionality
    async function extractTextFromImage() {
        try {
            if (!inputText.value.trim()) {
                showError('Please upload an image first');
                return;
            }

            loadingSpinner.style.display = 'block';

            const response = await fetch('/extract_text', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify({
                    image_data: inputText.value
                })
            });

            const data = await response.json();

            if (data.error) {
                showError(data.error);
                return;
            }

            outputText.value = data.text;
        } catch (error) {
            showError('Error extracting text from image. Please try again.');
            console.error('Extract text error:', error);
        } finally {
            loadingSpinner.style.display = 'none';
        }
    }


    // Event Listeners
    document.getElementById('rewriteBtn').addEventListener('click', () => processText('rewrite'));
    document.getElementById('summarizeBtn').addEventListener('click', () => processText('summarize'));
    document.getElementById('expandBtn').addEventListener('click', () => processText('expand'));
    document.getElementById('downloadBtn').addEventListener('click', downloadText);
    document.getElementById('sendChatBtn').addEventListener('click', sendChatMessage);
    document.getElementById('extractTextBtn').addEventListener('click', extractTextFromImage); // Added event listener

    chatInput.addEventListener('keypress', function(e) {
        if (e.key === 'Enter') {
            sendChatMessage();
        }
    });

    document.getElementById('quickRewriteBtn').addEventListener('click', async function() {
        const educationLevel = document.getElementById('educationLevel').value;
        const inputLength = inputText.value.split(/\s+/).length; // Count words in input

        let sophisticationLevel;
        switch(educationLevel) {
            case '15year':
                sophisticationLevel = '15-year-old high school student';
                break;
            case 'college':
                sophisticationLevel = 'college graduate from a good university';
                break;
            case 'masters':
                sophisticationLevel = "master's degree holder";
                break;
            case 'phd':
                sophisticationLevel = 'PhD level expert';
                break;
        }

        try {
            loadingSpinner.style.display = 'block';

            const response = await fetch('/process', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify({
                    text: inputText.value,
                    action: 'rewrite',
                    sophistication: sophisticationLevel,
                    length: `approximately ${inputLength} words`,
                    maintain_length: true
                })
            });

            const data = await response.json();

            if (data.error) {
                if (data.error.includes('rate limit') || data.error.includes('Rate limit')) {
                    showError('The system is currently busy. Please wait a moment before trying again.');
                } else {
                    showError(data.error);
                }
                return;
            }

            outputText.value = data.result;
        } catch (error) {
            showError('An error occurred while processing the text. Please try again later.');
        } finally {
            loadingSpinner.style.display = 'none';
        }
    });

    // Add author style rewrite functionality
    const authorStyleInput = document.getElementById('authorStyle');
    const styleRewriteBtn = document.getElementById('styleRewriteBtn');

    function handleStyleRewrite() {
        const authorStyle = authorStyleInput.value.trim();
        if (!authorStyle) {
            showError('Please enter an author name');
            return;
        }
        processText('rewrite', authorStyle);
    }

    authorStyleInput.addEventListener('keypress', function(e) {
        if (e.key === 'Enter') {
            handleStyleRewrite();
        }
    });

    styleRewriteBtn.addEventListener('click', handleStyleRewrite);
});