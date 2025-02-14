document.addEventListener('DOMContentLoaded', function() {
    const inputText = document.getElementById('inputText');
    const outputText = document.getElementById('outputText');
    const chatInput = document.getElementById('chatInput');
    const chatOutput = document.getElementById('chatOutput');
    const loadingSpinner = document.getElementById('loadingSpinner');

    async function processText(action) {
        try {
            loadingSpinner.style.display = 'block';
            const complexity = document.getElementById('complexityLevel').value;

            const response = await fetch('/process', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify({
                    text: inputText.value,
                    action: action,
                    complexity: complexity
                })
            });

            const data = await response.json();

            if (data.error) {
                showError(data.error);
                return;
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
            if (!message.trim()) return;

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
                showError(data.error);
                return;
            }

            chatOutput.value += `\nYou: ${message}\nAI: ${data.response}\n`;
            chatInput.value = '';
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

    function showError(message) {
        const errorDiv = document.getElementById('errorMessage');
        errorDiv.textContent = message;
        errorDiv.style.display = 'block';
        errorDiv.classList.add('show');
        setTimeout(() => {
            errorDiv.classList.remove('show');
            setTimeout(() => {
                errorDiv.style.display = 'none';
            }, 300);
        }, 5000);
    }

    // Event Listeners
    document.getElementById('rewriteBtn').addEventListener('click', () => processText('rewrite'));
    document.getElementById('summarizeBtn').addEventListener('click', () => processText('summarize'));
    document.getElementById('expandBtn').addEventListener('click', () => processText('expand'));
    document.getElementById('downloadBtn').addEventListener('click', downloadText);
    document.getElementById('sendChatBtn').addEventListener('click', sendChatMessage);

    chatInput.addEventListener('keypress', function(e) {
        if (e.key === 'Enter') {
            sendChatMessage();
        }
    });
});