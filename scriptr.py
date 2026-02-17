import requests
from bs4 import BeautifulSoup
import feedparser
import random
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import time
from urllib.parse import urljoin, urlparse
import logging

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

class ArticleScraper:
    def __init__(self, recipient_email, sender_email, sender_password, smtp_server="smtp.gmail.com", smtp_port=587):
        self.recipient_email = recipient_email
        self.sender_email = sender_email
        self.sender_password = sender_password
        self.smtp_server = smtp_server
        self.smtp_port = smtp_port
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
        })
    
    def get_random_article_from_rss(self, rss_url, site_name):
        """Try to get a random article from RSS feed first (most reliable)"""
        try:
            feed = feedparser.parse(rss_url)
            if feed.entries:
                random_entry = random.choice(feed.entries)
                return {
                    'title': random_entry.title,
                    'url': random_entry.link,
                    'site': site_name,
                    'description': getattr(random_entry, 'summary', '')[:200] + '...' if hasattr(random_entry, 'summary') else ''
                }
        except Exception as e:
            logging.warning(f"RSS failed for {site_name}: {e}")
        return None
    
    def scrape_articles_generic(self, url, site_name):
        """Generic article scraper - looks for common article link patterns"""
        try:
            response = self.session.get(url, timeout=10)
            response.raise_for_status()
            soup = BeautifulSoup(response.content, 'html.parser')
            
            # Common selectors for article links
            article_selectors = [
                'article a[href]',
                'h2 a[href]', 'h3 a[href]',
                '.post-title a[href]',
                '.entry-title a[href]',
                '.article-title a[href]',
                'a[href*="/article/"]',
                'a[href*="/post/"]',
                'a[href*="/blog/"]',
                'a[href*="/news/"]'
            ]
            
            articles = []
            base_url = f"https://{urlparse(url).netloc}"
            
            for selector in article_selectors:
                links = soup.select(selector)
                for link in links:
                    href = link.get('href')
                    title = link.get_text(strip=True)
                    
                    if href and title and len(title) > 10:  # Filter out short/empty titles
                        full_url = urljoin(base_url, href)
                        articles.append({
                            'title': title,
                            'url': full_url,
                            'site': site_name,
                            'description': ''
                        })
                
                if articles:  # If we found articles with this selector, use them
                    break
            
            if articles:
                return random.choice(articles)
            else:
                logging.warning(f"No articles found for {site_name}")
                return None
                
        except Exception as e:
            logging.error(f"Error scraping {site_name}: {e}")
            return None
    
    def get_random_article(self, website_config):
        """Get a random article from a website, trying RSS first, then scraping"""
        site_name = website_config['name']
        
        # Try RSS first if available
        if 'rss' in website_config:
            article = self.get_random_article_from_rss(website_config['rss'], site_name)
            if article:
                return article
        
        # Fall back to scraping
        if 'url' in website_config:
            return self.scrape_articles_generic(website_config['url'], site_name)
        
        return None
    
    def create_email_content(self, articles):
        """Create HTML email content"""
        html_content = """
        <html>
        <head>
            <style>
                body { font-family: Arial, sans-serif; line-height: 1.6; color: #333; }
                .header { background-color: #f4f4f4; padding: 20px; text-align: center; }
                .article { margin: 20px 0; padding: 15px; border-left: 4px solid #007cba; }
                .article-title { font-size: 18px; font-weight: bold; margin-bottom: 10px; }
                .article-link { color: #007cba; text-decoration: none; }
                .article-link:hover { text-decoration: underline; }
                .site-name { color: #666; font-size: 14px; margin-bottom: 5px; }
                .description { color: #555; font-size: 14px; margin-top: 10px; }
                .footer { margin-top: 30px; padding: 15px; background-color: #f9f9f9; text-align: center; font-size: 12px; color: #666; }
            </style>
        </head>
        <body>
            <div class="header">
                <h1>🎒 Your Daily Article Goody Bag</h1>
                <p>Here are your randomly selected articles from around the web!</p>
            </div>
        """
        
        for i, article in enumerate(articles, 1):
            html_content += f"""
            <div class="article">
                <div class="site-name">#{i} - {article['site']}</div>
                <div class="article-title">
                    <a href="{article['url']}" class="article-link" target="_blank">{article['title']}</a>
                </div>
                {f'<div class="description">{article["description"]}</div>' if article['description'] else ''}
            </div>
            """
        
        html_content += """
            <div class="footer">
                <p>Happy reading! 📚</p>
                <p><em>This email was generated automatically by your Article Scraper</em></p>
            </div>
        </body>
        </html>
        """
        
        return html_content
    
    def send_email(self, articles):
        """Send email with the collected articles"""
        try:
            msg = MIMEMultipart('alternative')
            msg['Subject'] = f"🎒 Daily Article Goody Bag - {len(articles)} Articles"
            msg['From'] = self.sender_email
            msg['To'] = self.recipient_email
            
            # Create HTML content
            html_content = self.create_email_content(articles)
            html_part = MIMEText(html_content, 'html')
            msg.attach(html_part)
            
            # Send email
            with smtplib.SMTP(self.smtp_server, self.smtp_port) as server:
                server.starttls()
                server.login(self.sender_email, self.sender_password)
                server.send_message(msg)
            
            logging.info(f"Email sent successfully to {self.recipient_email}")
            return True
            
        except Exception as e:
            logging.error(f"Error sending email: {e}")
            return False
    
    def run(self, websites):
        """Main function to scrape articles and send email"""
        logging.info("Starting article scraping...")
        articles = []
        
        for website in websites:
            logging.info(f"Scraping {website['name']}...")
            article = self.get_random_article(website)
            
            if article:
                articles.append(article)
                logging.info(f"✓ Found: {article['title'][:50]}...")
            else:
                logging.warning(f"✗ No article found for {website['name']}")
            
            # Be respectful - add delay between requests
            time.sleep(2)
        
        if articles:
            logging.info(f"Collected {len(articles)} articles. Sending email...")
            success = self.send_email(articles)
            if success:
                print(f"🎉 Successfully sent {len(articles)} articles to {self.recipient_email}")
            else:
                print("❌ Failed to send email")
        else:
            print("❌ No articles were collected")

# Example usage and configuration
if __name__ == "__main__":
    # EMAIL CONFIGURATION - UPDATE SENDER PASSWORD!
    RECIPIENT_EMAIL = "hrudey1@gmail.com"
    SENDER_EMAIL = "hrudey1@gmail.com"        # You can use same email or different sender
    SENDER_PASSWORD = "asrx stvs mrzi xtal"     # Gmail App Password (not regular password!)
    
    # YOUR 10 WEBSITES CONFIGURED
    websites = [
        {
            'name': 'Slate Star Codex',
            'rss': 'https://slatestarcodex.com/feed/',
            'url': 'https://slatestarcodex.com'
        },
        {
            'name': 'Hacker News',
            'url': 'https://news.ycombinator.com'
        },
        {
            'name': 'Astral Codex Ten',
            'rss': 'https://www.astralcodexten.com/feed',
            'url': 'https://www.astralcodexten.com'
        },
        {
            'name': 'r/slatestarcodex',
            'url': 'https://www.reddit.com/r/slatestarcodex'
        },
        {
            'name': 'r/singularity',
            'url': 'https://www.reddit.com/r/singularity'
        },
        {
            'name': 'r/AskHistorians',
            'url': 'https://www.reddit.com/r/AskHistorians'
        },
        {
            'name': 'Ribbonfarm',
            'rss': 'https://www.ribbonfarm.com/feed/',
            'url': 'https://www.ribbonfarm.com'
        },
        {
            'name': 'Melting Asphalt',
            'rss': 'https://meltingasphalt.com/feed/',
            'url': 'https://meltingasphalt.com'
        },
        {
            'name': 'Byron V (Substack)',
            'rss': 'https://byronv.substack.com/feed',
            'url': 'https://byronv.substack.com'
        },
        {
            'name': 'LessWrong',
            'rss': 'https://www.lesswrong.com/feed.xml',
            'url': 'https://www.lesswrong.com'
        }
    ]
    
    # Create and run scraper
    scraper = ArticleScraper(
        recipient_email=RECIPIENT_EMAIL,
        sender_email=SENDER_EMAIL,
        sender_password=SENDER_PASSWORD
    )
    
    scraper.run(websites)