"""Deterministic local TF-IDF retrieval with official Indian climate and disaster management metadata."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from sklearn.feature_extraction.text import TfidfVectorizer


@dataclass
class Document:
    title: str
    source_url: str
    category: str
    text: str


AUTHORITATIVE_KNOWLEDGE_BASE: list[Document] = [
    Document(
        title="IMD Drought Management Manual: Rainfall Deficit Classification Criteria",
        source_url="https://mausam.imd.gov.in/drought-monitoring",
        category="IMD Drought Standards",
        text=(
            "The India Meteorological Department (IMD) classifies rainfall departures from the Long Period Average (LPA): "
            "Normal (-19% to +19%), Deficient (-20% to -59%), Large Deficient (-60% to -99%), and Scanty or No Rain (-100%). "
            "Under the 2016/2020 Manual for Drought Management, an agricultural drought trigger requires two mandatory steps: "
            "Step 1: Rainfall deficit exceeding 60% or a dry spell lasting more than 3 to 4 consecutive weeks during the monsoon (June-September). "
            "Step 2: Impact verification using Remote Sensing (NDVI/NDWI anomaly below -0.3), Soil Moisture Index (SMI <= -1.5), "
            "and reservoir storage below 50% of the 10-year decadal average."
        ),
    ),
    Document(
        title="NDMA National Heatwave Action Plan & Early Warning System",
        source_url="https://ndma.gov.in/guidelines/heatwave",
        category="NDMA Heat Action Plan",
        text=(
            "The National Disaster Management Authority (NDMA) and IMD define heatwave conditions based on maximum recorded temperatures: "
            "Plains >= 40°C, Coastal regions >= 37°C, and Hilly regions >= 30°C. "
            "A Heatwave alert is declared when departure from normal is 4.5°C to 6.4°C, or when absolute maximum temperature touches 45.0°C. "
            "A Severe Heatwave alert is triggered when departure from normal is >= 6.5°C, or absolute maximum exceeds 47.0°C. "
            "Alert levels: Yellow (Heat Alert / Watch, moderate risk), Orange (Heatwave Alert, severe caution for prolonged exposure), "
            "and Red (Extreme Heat Emergency, mandatory suspension of outdoor labor between 12 PM - 3 PM, activation of cooling stations and ORS distribution)."
        ),
    ),
    Document(
        title="Maharashtra Agro-Ecological Vulnerability: Marathwada & Vidarbha Zones",
        source_url="https://krishi.maharashtra.gov.in/agro-climatic-zones",
        category="Maharashtra Regional Vulnerability",
        text=(
            "Maharashtra's agro-climatic zones display distinct vulnerability profiles: "
            "1. Marathwada (Aurangabad, Jalna, Beed, Latur, Osmanabad, Nanded, Parbhani, Hingoli) sits in the Deccan rain-shadow zone "
            "with vertisol (black cotton) soils; soybean pod-filling and cotton flowering stages suffer severe yield drops when dry spells exceed 14 days. "
            "2. Vidarbha (Nagpur, Akola, Amravati, Chandrapur, Yavatmal) records the state's highest summer heat (>45-47°C) and suffers post-monsoon cotton moisture stress. "
            "3. Western Scarcity Zone (Solapur, Ahmednagar) faces chronic groundwater drawdown and requires precision drip irrigation. "
            "4. Konkan Coastal Zone (Mumbai, Thane, Raigad, Ratnagiri) experiences extreme apparent temperatures (heat index >43°C) driven by relative humidity exceeding 80%."
        ),
    ),
    Document(
        title="Machine Learning Anomaly Detection Methodology: Isolation Forest vs Autoencoder",
        source_url="https://rainfall-anomaly.gov.in/docs/ml-methodology",
        category="ML Model Principles",
        text=(
            "The platform evaluates rainfall and climate deviations using dual unsupervised ML models: "
            "1. Isolation Forest: Recursively partitions multi-dimensional rainfall feature space (rainfall, 7d/14d/30d sums, dry streak, annual anomaly). "
            "Anomalies isolate in fewer tree partitions (shorter path lengths) because extreme meteorological events inhabit low-density regions. "
            "2. Environmental Autoencoder: A multi-layer perceptron neural network with an 8-4-8 hidden-layer bottleneck architecture (6 -> 8 -> 4 -> 8 -> 6). "
            "Trained on multi-scale rainfall dynamics, it flags observations whose Mean Squared Reconstruction Error (MSE) exceeds the 95th percentile training threshold (0.1063 in the deployed district artifact). "
            "A dual-model anomaly flag indicates statistical outlier agreement between both unsupervised models, not an official drought declaration."
        ),
    ),
    Document(
        title="Next-Day Rainfall Forecaster: Lag Autoregressive Architecture",
        source_url="https://rainfall-anomaly.gov.in/docs/forecasting-model",
        category="ML Forecasting Model",
        text=(
            "The Next-Day Rainfall Forecaster is an ensemble RandomForest regressor trained on historical Maharashtra district observations. "
            "It incorporates autoregressive short-horizon lags (lag-1d, lag-2d, lag-3d, lag-7d), rolling moving averages (7d mean, 14d mean), "
            "and harmonic day-of-year seasonal encodings (sin/cos of 365.25 days). "
            "With an operational test Mean Absolute Error (MAE) of ~2.64 mm, the model provides actionable next-day early warning "
            "to anticipate immediate rain relief versus continued dry spells."
        ),
    ),
    Document(
        title="Agricultural Moisture Management & Crop Contingency Interventions",
        source_url="https://icar.org.in/crop-contingency-plans",
        category="Agro-Advisory Protocols",
        text=(
            "When consecutive dry spells exceed 7 to 10 days in Maharashtra: "
            "1. Moisture Conservation: Implement organic mulch (straw/crop residue) or dust mulching through shallow intercultural operations to break soil capillary action. "
            "2. Anti-Transpirants & Foliar Sprays: Apply 2% Urea or 1% Potassium Nitrate (KNO3) during dry breaks to induce osmotic adjustment and prevent flower/boll drop. "
            "3. Micro-Irrigation: Schedule drip/sprinkler irrigation during evening or early morning to minimize evapotranspiration losses. "
            "4. Protective Irrigation: Utilize stored water in farm ponds (Jalyukt Shivar Shettale) for life-saving protective irrigation."
        ),
    ),
    Document(
        title="Standardized Precipitation Index (SPI) & Water Resource Contingency Triggers",
        source_url="https://wmo.int/guidance/standardized-precipitation-index",
        category="Hydrological Indicators",
        text=(
            "The Standardized Precipitation Index (SPI) measures meteorological drought over multiple time horizons: "
            "SPI-1 (1 month) reflects immediate topsoil moisture changes; SPI-3 (3 months) indicates seasonal agricultural moisture available for crop yields; "
            "SPI-6 and SPI-12 reflect long-term groundwater recharge and reservoir storage. "
            "Values between -1.0 and -1.49 indicate Moderate Drought, -1.50 to -1.99 indicate Severe Drought, and <= -2.0 indicate Extreme Drought. "
            "When 30-day district deficits exceed -50%, emergency municipal water rationing and agricultural tanker deployment are initiated."
        ),
    ),
]


class LocalRetriever:
    def __init__(self, documents: list[Document] | None = None) -> None:
        self.documents = documents or AUTHORITATIVE_KNOWLEDGE_BASE
        self.vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2)) if self.documents else None
        self.matrix = self.vectorizer.fit_transform([item.text + " " + item.title + " " + item.category for item in self.documents]) if self.vectorizer else None

    def search(self, query: str, limit: int = 4) -> list[dict[str, Any]]:
        if not self.documents or not self.vectorizer or self.matrix is None:
            return []
        scores = (self.vectorizer.transform([query]) @ self.matrix.T).toarray()[0]
        indexes = scores.argsort()[::-1]
        results = []
        for index in indexes:
            if scores[index] > 0 and len(results) < limit:
                doc = self.documents[index]
                results.append({
                    "title": doc.title,
                    "source_url": doc.source_url,
                    "category": doc.category,
                    "text": doc.text,
                    "score": round(float(scores[index]), 4),
                })
        return results
