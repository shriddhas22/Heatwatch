"""Social media posts generator for synthetic corpus."""
import numpy as np
import pandas as pd
from datetime import datetime, timedelta
from typing import List, Dict


class SocialPostsGenerator:
    """Generate synthetic social media posts for sentiment and topic analysis."""
    
    def __init__(self, seed: int = 42, years: int = 5):
        """Initialize generator."""
        self.seed = seed
        self.years = years
        np.random.seed(seed)
        self.rng = np.random.RandomState(seed)
        
        # Topic templates for different regions and seasons
        self.topics = ['health', 'water', 'power', 'transport', 'farming', 'school/work']
        self.platforms = ['Platform A', 'Platform B', 'Forum', 'Video Comments']
        self.languages = ['en', 'hi', 'mr']
        self.regions = [
            'Delhi', 'Rajasthan', 'Uttar Pradesh', 'Bihar', 'Maharashtra',
            'Karnataka', 'Tamil Nadu', 'Telangana', 'Gujarat', 'Madhya Pradesh',
            'West Bengal', 'Himachal Pradesh', 'Kerala', 'Punjab', 'Assam'
        ]
        self.sentiments = ['positive', 'neutral', 'negative']
        self.emotions = ['anger', 'fear', 'joy', 'sadness', 'concern', 'trust']
    
    def generate_posts_for_date(self, date: datetime, heatwave_intensity: float = 0.0) -> List[Dict]:
        """Generate posts for a specific date."""
        posts = []
        
        # Base volume ~20-50 posts per day across India
        base_volume = self.rng.randint(20, 50)
        
        # Heatwave drives volume (lag of 1-3 days typically)
        heat_driven_volume = int(base_volume * heatwave_intensity * 2.5)
        
        total_posts = base_volume + heat_driven_volume
        
        month = date.month
        
        for _ in range(total_posts):
            # Distribute across regions
            region = self.rng.choice(self.regions)
            
            # Language distribution (regional)
            if region in ['Bihar', 'Uttar Pradesh', 'Delhi', 'Madhya Pradesh']:
                language = self.rng.choice(['en', 'hi'], p=[0.4, 0.6])
            elif region in ['Maharashtra', 'Karnataka', 'Tamil Nadu']:
                language = self.rng.choice(['en', 'mr', 'hi'], p=[0.4, 0.3, 0.3])
            else:
                language = self.rng.choice(self.languages)
            
            # Topic influenced by season
            if month in [4, 5, 6]:  # Summer - heat stress topics prevalent
                if heatwave_intensity > 0.5:
                    topic = self.rng.choice(self.topics, p=[0.35, 0.20, 0.15, 0.10, 0.15, 0.05])
                else:
                    topic = self.rng.choice(self.topics, p=[0.20, 0.15, 0.15, 0.15, 0.25, 0.10])
            elif month in [7, 8, 9]:  # Monsoon
                topic = self.rng.choice(self.topics, p=[0.15, 0.25, 0.10, 0.15, 0.25, 0.10])
            else:
                topic = self.rng.choice(self.topics, p=[0.15, 0.10, 0.10, 0.20, 0.30, 0.15])
            
            # Sentiment influenced by heatwave
            if heatwave_intensity > 0.7:
                sentiment = self.rng.choice(self.sentiments, p=[0.05, 0.25, 0.70])
            elif heatwave_intensity > 0.3:
                sentiment = self.rng.choice(self.sentiments, p=[0.10, 0.40, 0.50])
            else:
                sentiment = self.rng.choice(self.sentiments, p=[0.30, 0.50, 0.20])
            
            # Emotion correlates with sentiment
            if sentiment == 'negative':
                emotion = self.rng.choice(['anger', 'fear', 'sadness', 'concern'], p=[0.25, 0.25, 0.25, 0.25])
            elif sentiment == 'positive':
                emotion = self.rng.choice(['joy', 'trust'], p=[0.7, 0.3])
            else:
                emotion = self.rng.choice(self.emotions, p=[0.05, 0.05, 0.10, 0.05, 0.40, 0.35])
            
            # Generate text based on topic and sentiment
            text = self.generate_post_text(topic, sentiment, emotion, language, heatwave_intensity)
            
            # Platform
            platform = self.rng.choice(self.platforms)
            
            # Engagement (viral posts have higher engagement)
            base_engagement = self.rng.randint(5, 50)
            if sentiment == 'negative' and heatwave_intensity > 0.5:
                engagement_multiplier = self.rng.uniform(2, 8)  # Viral distress posts
            else:
                engagement_multiplier = self.rng.uniform(0.5, 2)
            
            likes = int(base_engagement * engagement_multiplier)
            shares = int(likes * self.rng.uniform(0.05, 0.20))
            replies = int(likes * self.rng.uniform(0.10, 0.30))
            
            # Hashtags
            hashtags = self.generate_hashtags(topic, region, language)
            
            # Misinformation flag (2-3% of posts)
            is_misinformation = self.rng.random() < 0.025
            flagged_reason = None
            if is_misinformation:
                flagged_reason = self.rng.choice([
                    'fake_cure', 'false_alert', 'unverified_claim', 'misleading_data'
                ])
            
            # Timestamp with slight randomization
            post_time = date + timedelta(seconds=self.rng.randint(0, 86400))
            
            posts.append({
                'timestamp': post_time,
                'platform': platform,
                'account_handle': self.generate_handle(),
                'text': text,
                'region': region,
                'language': language,
                'sentiment': sentiment,
                'emotion': emotion,
                'topic': topic,
                'likes': likes,
                'shares': shares,
                'replies': replies,
                'hashtags': hashtags,
                'is_misinformation': is_misinformation,
                'flagged_reason': flagged_reason,
            })
        
        return posts
    
    def generate_post_text(self, topic: str, sentiment: str, emotion: str, 
                          language: str, heatwave_intensity: float) -> str:
        """Generate post text based on topic and sentiment."""
        # Simplified - in production would have much more variety
        
        templates_en = {
            'health': {
                'negative': [
                    "Heat wave alert! Stay hydrated and avoid going out in peak hours. Protect elderly family members.",
                    "Another person hospitalized due to heat stroke. This is getting dangerous!",
                    "Why isn't the government doing more for heat relief? Too many deaths.",
                ],
                'positive': [
                    "Drinking plenty of water and staying inside. Hope this heat passes soon.",
                    "Community center opened cooling station. Great initiative!",
                ],
                'neutral': [
                    "Weather report: High temperature expected tomorrow. Take precautions.",
                    "Health advisory issued for the upcoming heat wave.",
                ]
            },
            'water': {
                'negative': [
                    "No water again! Tankers not arriving. This heat is unbearable without water.",
                    "Water shortage during peak summer heat. Disaster management needed.",
                ],
                'positive': [
                    "Finally got water supply. Grateful for the timely delivery.",
                ],
                'neutral': [
                    "Water supply schedule for this week announced.",
                ]
            },
            'power': {
                'negative': [
                    "Power cut in the middle of this heat wave. Fans not working. Unbearable!",
                    "Electricity blackout again. The grid can't handle summer demand.",
                ],
                'positive': [
                    "Power restored after hours. Relief finally.",
                ],
                'neutral': [
                    "Power cuts expected due to high demand.",
                ]
            },
            'transport': {
                'negative': [
                    "Impossible to travel in this heat. AC buses not running.",
                    "Roads are burning. No transportation available.",
                ],
                'positive': [
                    "Good public transport arrangements during peak hours.",
                ],
                'neutral': [
                    "Travel advisory during heat wave issued.",
                ]
            },
            'farming': {
                'negative': [
                    "Crops dying in this extreme heat. Will lose everything this season.",
                    "Irrigation system failed. Farmers in distress.",
                ],
                'positive': [
                    "Crop watering program started by NGO. Thank goodness.",
                ],
                'neutral': [
                    "Agricultural advisory for summer crops issued.",
                ]
            },
            'school/work': {
                'negative': [
                    "Schools should be closed in this heat. Kids are suffering.",
                    "Can't work in this weather. Why is office still open?",
                ],
                'positive': [
                    "School declared holiday due to heat. Kids relieved.",
                    "Work from home approved due to extreme heat. Good call.",
                ],
                'neutral': [
                    "Heat holidays announced for schools.",
                ]
            }
        }
        
        if language == 'en':
            text_options = templates_en.get(topic, {}).get(sentiment, templates_en[topic]['neutral'])
            return self.rng.choice(text_options)
        elif language == 'hi':
            return f"[Hindi text about {topic} with {sentiment} sentiment]"
        else:  # Marathi
            return f"[Marathi text about {topic} with {sentiment} sentiment]"
    
    def generate_hashtags(self, topic: str, region: str, language: str) -> List[str]:
        """Generate relevant hashtags."""
        region_hashtag = f"#{region.lower().replace(' ', '')}"
        topic_hashtag = f"#{topic.replace('/', '')}"
        
        if language == 'hi':
            generic = ['#गर्मी', '#सावधान', '#स्वास्थ्य']
        elif language == 'mr':
            generic = ['#उष्णता', '#सतर्कता', '#आरोग्य']
        else:
            generic = ['#HeatWave', '#IndiaHeat', '#StaySafe']
        
        hashtags = [region_hashtag, topic_hashtag] + self.rng.choice(generic, size=1, replace=False).tolist()
        return hashtags
    
    def generate_handle(self) -> str:
        """Generate a fake social media handle."""
        prefixes = ['user', 'heat', 'weather', 'climate', 'citizen', 'advocate']
        suffix = self.rng.randint(1, 999)
        prefix = self.rng.choice(prefixes)
        return f"@{prefix}_{suffix}"
    
    def generate_full_corpus(self, start_date: datetime) -> pd.DataFrame:
        """Generate entire 5-year corpus of posts."""
        all_posts = []
        current_date = start_date
        end_date = start_date + timedelta(days=365 * self.years)
        
        while current_date < end_date:
            # Intensity based on month (higher in Apr-Jun)
            month = current_date.month
            if month in [4, 5, 6]:
                base_intensity = 0.7
            elif month in [1, 2, 12]:
                base_intensity = 0.1
            else:
                base_intensity = 0.3
            
            # Add random variation
            heatwave_intensity = base_intensity + self.rng.normal(0, 0.2)
            heatwave_intensity = np.clip(heatwave_intensity, 0, 1)
            
            posts = self.generate_posts_for_date(current_date, heatwave_intensity)
            all_posts.extend(posts)
            
            current_date += timedelta(days=1)
        
        return pd.DataFrame(all_posts)
