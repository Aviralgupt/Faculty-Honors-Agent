document.addEventListener('DOMContentLoaded', () => {
    const chatToggleBtn = document.getElementById('chatToggleBtn');
    const closeChatBtn = document.getElementById('closeChat');
    const chatWindow = document.getElementById('chatWindow');
    const chatForm = document.getElementById('chatForm');
    const userInput = document.getElementById('userInput');
    const chatMessages = document.getElementById('chatMessages');
    const typingIndicator = document.getElementById('typingIndicator');
    const statusMessage = document.getElementById('statusMessage');

    let isChatOpen = false;
    let hasGreeted = false;

    const initialGreeting = `Hi, I am Faculty Honors Rocky to help you with your journey! Let me tell you about USF Faculty Honors Achievements.<br><br>
<details style="margin: 10px 0; cursor: pointer; background: #f8fafc; padding: 12px; border-radius: 12px; border: 1px solid #e2e8f0;">
  <summary style="font-weight: bold; color: #007A5E; outline: none;">📖 Read more about USF Faculty Honors...</summary>
  <div style="margin-top: 10px; font-size: 0.9em; line-height: 1.4;">
    <b>Overview</b><br>
    The office of Faculty Honors, Prizes & Awards is one of the many initiatives implemented by USF Research to support faculty achievement and recognition. Academic and honorific awards are considered among the highest accolades for faculty distinction. These awards, collectively, also provide an important perspective of the university's growing worldwide reputation.<br><br>
    <b>Our Services Include:</b><br>
    <ul style="padding-left: 15px; margin: 5px 0;">
      <li>Identifying and communicating upcoming award opportunities.</li>
      <li>Curating an interactive, searchable online database of more than 2,000 external award opportunities.</li>
      <li>Presenting educational programming about award opportunities.</li>
      <li>Facilitating the application/nomination process and related materials.</li>
      <li>Fostering pathways to nomination for early-career, mid-career, and distinguished faculty.</li>
    </ul>
    <i>ACLS Building Blocks Innovation in Action: Faculty Honors at the University of South Florida</i>
  </div>
</details>
<br><b>What is your name and how can I help you today?</b>`;

    function toggleChat() {
        isChatOpen = !isChatOpen;
        if (isChatOpen) {
            chatWindow.classList.add('open');
            if (!hasGreeted) {
                appendMessage('agent-message', initialGreeting);
                hasGreeted = true;
            }
            userInput.focus();
        } else {
            chatWindow.classList.remove('open');
        }
    }

    chatToggleBtn.addEventListener('click', toggleChat);
    closeChatBtn.addEventListener('click', toggleChat);

    function appendMessage(className, htmlContent) {
        const msgDiv = document.createElement('div');
        msgDiv.className = `message ${className}`;
        msgDiv.innerHTML = htmlContent;
        chatMessages.appendChild(msgDiv);
        
        // Scroll to bottom
        chatMessages.scrollTop = chatMessages.scrollHeight;
    }

    const sessionId = Math.random().toString(36).substring(2, 15);

    chatForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        const text = userInput.value.trim();
        if (!text) return;

        // Add user message
        appendMessage('user-message', text);
        userInput.value = '';
        
        // Show indicator 
        typingIndicator.style.display = 'flex';
        statusMessage.textContent = 'Rocky is thinking...';
        chatMessages.scrollTop = chatMessages.scrollHeight;

        try {
            // Initiate polling or server-sent-events for status if we had it, 
            // but for a simple fetch we'll just wait for the response.
            const response = await fetch('/api/chat', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ message: text, session_id: sessionId })
            });
            
            const data = await response.json();
            typingIndicator.style.display = 'none';
            statusMessage.textContent = '';
            
            if (data.reply) {
                let formattedReply = data.reply.replace(/\n/g, '<br>').replace(/\*\*(.*?)\*\*/g, '<b>$1</b>').replace(/\*(.*?)\*/g, '<i>$1</i>');
                appendMessage('agent-message', formattedReply);
            } else {
                appendMessage('agent-message', 'Sorry, I encountered an error. Please try again.');
            }
        } catch (error) {
            console.error(error);
            typingIndicator.style.display = 'none';
            statusMessage.textContent = '';
            appendMessage('agent-message', 'Sorry, could not connect to the server.');
        }
    });
});
