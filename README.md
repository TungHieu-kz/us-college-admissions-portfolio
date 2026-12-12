# US College Admissions Lead Generation



## Project Overview



This project builds a Python-based data pipeline to process U.S. higher education institution data from the National Center for Education Statistics (NCES) IPEDS dataset.



The objective is to clean, validate, standardize, and organize institutional information into a structured database that can support college admissions research and lead generation.



## Data Source



- Source: [NCES IPEDS](https://nces.ed.gov/ipeds/)

- Dataset: HD2025

- Original records: 5,985



## Project Workflow



| Step | Process |

|---|---|

| 01 | Download and extract IPEDS dataset |

| 02 | Inspect dataset structure and data quality |

| 03 | Clean and standardize institution data |

| 04 | Filter and classify institutions |

| 05 | Standardize website and admissions URLs |

| 06 | Check website accessibility |

| 07 | Discover potential admissions pages and application URLs |

| 08A | Prepare the college president lead database |



## Key Results



- Processed 5,985 original institutional records.

- Prepared a structured database containing 5,916 institutions.

- Identified 4,145 potential admissions pages for further review.

- Identified 3,034 potential application URLs for further review.

- Exported the final database into Excel and CSV formats.



**Note:** Automatically classified admissions and application URLs are candidates, not verified results. Manual content verification is recommended.



## Tools & Technologies



- Python

- Pandas

- Requests

- BeautifulSoup

- Excel

- CSV



## Project Structure



```text

US_College_Admissions_Portfolio/

├── 01_Documentation/

├── 04_Scraping/

├── assets/

├── cleaned/

├── data/

├── reports/

├── tests/

└── README.md

```



## Limitations



- Website accessibility may vary due to network restrictions, SSL errors, timeouts, and server responses.

- Automatically discovered URLs require manual verification.

- The project uses publicly available institutional data and is intended for research and portfolio demonstration.



## Author



Data Analysis Portfolio Project

