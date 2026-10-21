In this project, building a web application using Flask, which allows users to upload documents (PDF, TXT, DOCX, or IPYNB) and generate multiple-choice questions (MCQs) based on the content of the uploaded file. Here's a detailed breakdown of what we are doing:

## Setup

### Using Docker Compose (Recommended)

The easiest way to run this application is using Docker Compose, which will automatically set up both the MCQ generator app and the France Student AI API wrapper.

#### Prerequisites

- Docker and Docker Compose installed

#### Steps

1. **Configure France Student credentials**

   Copy the example environment file and update it with your France Student credentials:

   ```bash
   cp france-student-ai-api-wrapper/.env.example france-student-ai-api-wrapper/.env
   ```

   Edit `france-student-ai-api-wrapper/.env` and add your credentials:

   ```
   LOGIN_USER=your_username
   LOGIN_PASS=your_password
   ```

   Also update the main `.env` file if needed (the MCQ app will use these credentials):

   ```bash
   cp .env .env.bak  # backup original
   ```

   Edit `.env` and set:

   ```
   FRANCE_STUDENT_USER=your_username
   FRANCE_STUDENT_PASS=your_password
   ```

2. **Build and start the services**

   ```bash
   docker-compose up --build
   ```

   This will:
   - Build and start the France Student AI API wrapper on port 3000
   - Build and start the MCQ generator app on port 8000

3. **Access the application**

   Open your browser and go to: `http://localhost:8000`

#### Optional HTTPS mode

The default Compose command still runs the site on HTTP:

```bash
docker compose up --build
```

To enable HTTPS, enable the `https` Compose profile:

```bash
docker compose --profile https up --build
```

Then open: `https://localhost/`

If someone opens `http://localhost/` while the HTTPS profile is running, Caddy redirects automatically to `https://localhost/` on port `443`.

Note: with `localhost`, your browser may show a certificate warning because the certificate is generated locally by Caddy.

For a real public domain with automatic Let's Encrypt certificates, point your domain DNS to the server, make sure ports `80` and `443` are open, then run:

```bash
SITE_DOMAIN=example.com \
docker compose --profile https up --build -d
```

In HTTPS mode, the `caddy` service is added as a reverse proxy on ports `80` and `443`. Port `80` only redirects users to HTTPS on port `443`.

### Local Development Setup

For local development without Docker:

1. **Create and activate a virtual environment**

   ```bash
   python3 -m venv venv
   source venv/bin/activate
   ```

2. **Install Python dependencies**

   ```bash
   pip install -r requirements.txt
   ```

3. **Install Node.js dependencies for the API wrapper**

   ```bash
   cd france-student-ai-api-wrapper
   npm install
   cd ..
   ```

4. **Configure France Student credentials**

   Create a `.env` file in the project root:

   ```
   FRANCE_STUDENT_USER=your_username
   FRANCE_STUDENT_PASS=your_password
   FRANCE_STUDENT_API_URL=http://localhost:3000
   ```

   Create a `.env` file in `france-student-ai-api-wrapper/`:

   ```
   LOGIN_USER=your_username
   LOGIN_PASS=your_password
   PORT=3000
   ```

5. **Start the France Student API wrapper** (in a separate terminal)

   ```bash
   cd france-student-ai-api-wrapper
   npm start
   ```

6. **Start the Flask app**

   ```bash
   python3 app.py
   ```

   The app will be available at: `http://localhost:8000`

## How It Works

The application now uses the France Student AI API for generating MCQs:

1. User uploads a document (PDF, TXT, DOCX, or IPYNB)
2. The Flask app extracts text from the document
3. It sends a prompt to the France Student AI API wrapper
4. The wrapper authenticates with France Student and calls their AI service
5. The response is parsed and formatted as MCQs
6. Results are displayed and downloadable as TXT or PDF

## Run as a service (systemd --user)

```bash
mkdir -p ~/.config/systemd/user ~/.config
cp mcq-generator.service ~/.config/systemd/user/mcq-generator.service
printf 'FRANCE_STUDENT_USER=your_username\nFRANCE_STUDENT_PASS=your_password\n' > ~/.config/mcq-generator.env
systemctl --user daemon-reload
systemctl --user enable --now mcq-generator
```

## Run with Docker Compose (port 8000)

1) Create a `.env` file next to `docker-compose.yml`:

```bash
cat > .env <<'EOF'
GOOGLE_API_KEY=YOUR_KEY_HERE
# GEMINI_MODEL=gemini-2.5-flash
EOF
```

2) Build and start:

```bash
docker compose up --build
```

Then open: `http://localhost:8000/`


![WhatsApp Image 2024-10-20 at 17 18 59_dd44d295](https://github.com/user-attachments/assets/0252bcde-1236-4fc9-951c-c100ef89bc12)

![WhatsApp Image 2024-10-20 at 16 38 36_8afb3a67](https://github.com/user-attachments/assets/4e3824d9-d9ee-4947-a379-947ea40be99e)
<img width="767" alt="image" src="https://github.com/user-attachments/assets/2f303730-bb63-4561-80c7-a84d90edbf8d">

![WhatsApp Image 2024-10-20 at 17 27 46_11017529](https://github.com/user-attachments/assets/201e714d-967f-4faf-91a6-0534e36557a4)

![WhatsApp Image 2024-10-20 at 17 25 53_56344f62](https://github.com/user-attachments/assets/80d87df8-2896-458c-925a-77317fb53388)

<img width="350" alt="image" src="https://github.com/user-attachments/assets/57e4a18a-e593-4cb2-b10f-3e59e4ea25ea">

![WhatsApp Image 2024-10-20 at 17 28 33_a225c9f1](https://github.com/user-attachments/assets/d7a23554-a215-4d89-a81c-38a9a27a2f46)
<img width="783" alt="image" src="https://github.com/user-attachments/assets/6fe2cc87-b422-400f-babd-6f1911fbf2e0">

1. File Upload Handling
Flask Web Application: Using Flask as the web framework to build the backend. <br>
File Upload: Users can upload a document (PDF, TXT, DOCX, or IPYNB). Jupyter notebooks are converted from their Markdown/code cells and readable textual outputs before generation. The file is processed on the server side after it is uploaded. <br>
File Type Check: In the allowed_file function, you check if the uploaded file has an extension of pdf, txt, docx, or ipynb. This ensures that only valid file types are uploaded. <br>
2. Extracting Text from Uploaded Files <br>
Extracting Text: After the user uploads a file, you use the extract_text_from_file function to extract the text from the file. This function handles different file types:
PDF: You use the pdfplumber library to extract text from PDF files. <br>
DOCX: For DOCX files, you use the python-docx library to extract the text from the document.
TXT: For plain text files, you simply read the file and return its contents. <br>
IPYNB: Jupyter notebooks are parsed as JSON and converted from their Markdown/code cells and readable textual outputs. Binary outputs such as images are excluded. <br>
Text Extraction Workflow: Once the file is uploaded, the extracted text is passed to the MCQ generator function.
3. Generating MCQs from the Extracted Text <br>
Generative AI: You are leveraging Google's Gemini AI model (via google.generativeai) to generate MCQs from the extracted text. This is done in the Question_mcqs_generator function. <br>
Prompt for AI: The AI is prompted to generate a set number of MCQs based on the text provided. The format of the MCQs is:
less <br>
## MCQ <br>
Question: [question] <br>
A) [option A] <br>
B) [option B] <br>
C) [option C] <br>
D) [option D] <br>
Correct Answer: [correct option]
Text-Based MCQ Generation: The AI model processes the text and generates a response that contains multiple MCQs, each with a clear question, four possible answers, and the correct answer. <br>
4. Saving the Generated MCQs <br>
Saving as TXT: After generating the MCQs, they are saved in a .txt file using the save_mcqs_to_file function. <br>
Saving as PDF: You use the create_pdf function to convert the MCQs into a PDF file using the FPDF library. This PDF is also saved in the RESULTS_FOLDER. <br>
5. Displaying the Generated MCQs <br>
Results Page: Once the MCQs are generated, the user is redirected to a results page (rendered via the results.html template) where they can view the MCQs in a well-formatted layout. <br>
MCQ Display: The MCQs are displayed on the webpage with options (A, B, C, D) and the correct answer hidden by default. Users can click a button to reveal the correct answer.
Download Links: The user is also given the option to download the generated MCQs in both TXT and PDF formats.
6. User Interface <br>
Upload Form: The index.html template provides a simple form where users can upload their document and specify the number of MCQs they want. <br>
Responsive Design: The frontend is designed to be responsive, so it looks good on both desktop and mobile devices. <br>
Styling: You are using custom CSS in both the index.html and results.html templates to ensure the user interface is clean and visually appealing. <br>
7. Flask Routes and API Endpoints <br>
Route /: This is the home page, where the user can upload the file and specify how many questions they want to generate.
Route /generate: This route handles the file upload and MCQ generation process. It is responsible for extracting text, generating MCQs, and displaying the results.
Route /download/<filename>: This route allows users to download the generated MCQ files (both TXT and PDF). <br>
8. Additional Features <br>
Answer Toggle: In the results.html template, you provide a "Click to view answer" button that allows the user to toggle the visibility of the correct answers for each MCQ. <br>
File Management: The uploaded files are saved in the UPLOAD_FOLDER, and the generated results (TXT and PDF files) are saved in the RESULTS_FOLDER. These files are then made available for the user to download. <br>
Flow Summary: <br>
User uploads a file (PDF, DOCX, or TXT) through the form on the homepage. <br>
Text is extracted from the file using different libraries based on the file type. <br>
The AI model generates the requested number of MCQs based on the extracted text. <br>
The generated MCQs are saved in both TXT and PDF formats. <br>
The MCQs are displayed to the user on a results page, with the ability to toggle the visibility of the correct answer. <br>
The user can download the MCQs in TXT or PDF format.
Tech Stack: <br>
Backend: Flask (Python) <br>
AI: Google Generative AI (Gemini Model) <br>
File Handling: pdfplumber, python-docx, FPDF <br>
Frontend: HTML, CSS (Responsive Design) <br>
Deployment: Local development (Flask server) <br>
This project combines file processing, natural language processing (using an AI model), and dynamic web development to generate MCQs automatically from various text formats.
