import React, { useState, useEffect, useRef } from 'react';
import './App.css';

const API_BASE = 'http://localhost:8000';

function App() {
  const [file, setFile] = useState(null);
  const [uploadStatus, setUploadStatus] = useState(null);
  const [isProcessing, setIsProcessing] = useState(false);
  const [currentProcess, setCurrentProcess] = useState(null);
  const [filesStatus, setFilesStatus] = useState({});
  const [error, setError] = useState(null);
  const [listingsData, setListingsData] = useState([]);
  const [qaDecisions, setQaDecisions] = useState({});
  const [lightbox, setLightbox] = useState({ open: false, images: [], currentIndex: 0, listingId: '' });
  const eventSourceRef = useRef(null);
  const scrapingEventSourceRef = useRef(null);

  // Check files status on mount and after operations
  const checkFilesStatus = async () => {
    try {
      const response = await fetch(`${API_BASE}/files/status`);
      if (response.ok) {
        const data = await response.json();
        setFilesStatus(data);
      }
    } catch (err) {
      console.error('Failed to check files status:', err);
    }
  };

  // Fetch listings data
  const fetchListingsData = async () => {
    try {
      const response = await fetch(`${API_BASE}/listings/data`);
      if (response.ok) {
        const data = await response.json();
        setListingsData(data.listings || []);
      }
    } catch (err) {
      console.error('Failed to fetch listings data:', err);
    }
  };

  useEffect(() => {
    checkFilesStatus();
    fetchListingsData();
    connectToProgress();
    
    return () => {
      if (eventSourceRef.current) {
        eventSourceRef.current.close();
      }
      if (scrapingEventSourceRef.current) {
        scrapingEventSourceRef.current.close();
      }
    };
  }, []);

  const connectToProgress = () => {
    if (eventSourceRef.current) {
      eventSourceRef.current.close();
    }
    
    const eventSource = new EventSource(`${API_BASE}/listings/progress`);
    eventSourceRef.current = eventSource;
    
    eventSource.onmessage = (event) => {
      if (event.data) {
        try {
          const update = JSON.parse(event.data);
          setListingsData(prev => {
            const updated = prev.map(listing => {
              if (listing.listing_id === update.listing_id) {
                return {
                  ...listing,
                  status: update.status,
                  annotation: update.annotation || listing.annotation,
                  confidence_score: update.confidence_score || listing.confidence_score || 0
                };
              }
              return listing;
            });
            // Sort by confidence score ascending (low confidence first for QA review)
            return updated.sort((a, b) => (a.confidence_score || 0) - (b.confidence_score || 0));
          });
        } catch (e) {
          // Ignore parse errors for heartbeats
        }
      }
    };
    
    eventSource.onerror = () => {
      eventSource.close();
      setTimeout(connectToProgress, 3000);
    };
  };

  // Connect to scraping progress SSE for real-time updates
  const connectToScrapingProgress = () => {
    if (scrapingEventSourceRef.current) {
      scrapingEventSourceRef.current.close();
    }
    
    const eventSource = new EventSource(`${API_BASE}/scraping/progress`);
    scrapingEventSourceRef.current = eventSource;
    
    eventSource.onmessage = (event) => {
      if (event.data) {
        try {
          const update = JSON.parse(event.data);
          if (update.type === 'scraping' && update.listing_id) {
            // Add or update listing in real-time
            setListingsData(prev => {
              const existingIndex = prev.findIndex(l => l.listing_id === update.listing_id);
              
              // Format categories as string for display (matches API format)
              const categoriesStr = (update.categories || []).join(' > ');
              
              const newListing = {
                listing_id: update.listing_id,
                scraped_categories: categoriesStr,  // Match the field name expected by the table
                images: update.images || [],
                status: update.ad_status || 'scraped',
                annotation: '',
                confidence_score: 0
              };
              
              if (existingIndex >= 0) {
                // Update existing listing
                const updated = [...prev];
                updated[existingIndex] = { ...updated[existingIndex], ...newListing };
                return updated;
              } else {
                // Add new listing
                return [...prev, newListing];
              }
            });
          }
        } catch (e) {
          // Ignore parse errors for heartbeats
        }
      }
    };
    
    eventSource.onerror = () => {
      eventSource.close();
    };
  };

  // Disconnect scraping progress SSE
  const disconnectScrapingProgress = () => {
    if (scrapingEventSourceRef.current) {
      scrapingEventSourceRef.current.close();
      scrapingEventSourceRef.current = null;
    }
  };

  const handleFileChange = (e) => {
    const selectedFile = e.target.files[0];
    if (selectedFile) {
      if (selectedFile.name.endsWith('.xlsx') || selectedFile.name.endsWith('.xls')) {
        setFile(selectedFile);
        setError(null);
      } else {
        setError('Please select an Excel file (.xlsx or .xls)');
        setFile(null);
      }
    }
  };

  const handleUpload = async () => {
    if (!file) {
      setError('Please select a file first');
      return;
    }

    const formData = new FormData();
    formData.append('file', file);

    try {
      setIsProcessing(true);
      setUploadStatus('uploading');
      setError(null);
      
      const response = await fetch(`${API_BASE}/upload`, {
        method: 'POST',
        body: formData,
      });

      if (!response.ok) {
        const errorData = await response.json();
        throw new Error(errorData.detail || 'Upload failed');
      }

      setUploadStatus('success');
      checkFilesStatus();
    } catch (err) {
      setUploadStatus('error');
      setError(err.message);
    } finally {
      setIsProcessing(false);
    }
  };

  const handleScrape = async () => {
    try {
      setIsProcessing(true);
      setCurrentProcess('scraping');
      setError(null);
      setListingsData([]);  // Clear previous data
      setQaDecisions({});
      
      // Connect to scraping progress SSE for real-time updates
      connectToScrapingProgress();

      const response = await fetch(`${API_BASE}/scrape`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({ input_excel: 'listings.xlsx' }),
      });

      if (!response.ok) {
        const errorData = await response.json();
        throw new Error(errorData.detail || 'Scraping failed');
      }

      checkFilesStatus();
      // Final fetch to ensure we have all data (in case any SSE updates were missed)
      fetchListingsData();
    } catch (err) {
      setError(err.message);
    } finally {
      setIsProcessing(false);
      disconnectScrapingProgress();  // Disconnect SSE when done
      setCurrentProcess(null);
    }
  };

  const handleAnnotate = async () => {
    try {
      setIsProcessing(true);
      setCurrentProcess('annotating');
      setError(null);
      setQaDecisions({});
      
      await fetch(`${API_BASE}/reset-progress`, { method: 'POST' });
      
      setListingsData(prev => prev.map(listing => ({
        ...listing,
        status: 'pending',
        annotation: ''
      })));

      const response = await fetch(`${API_BASE}/annotate`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          input_excel: 'output_with_categories.xlsx',
          output_excel: 'final_output.xlsx',
        }),
      });

      if (!response.ok) {
        const errorData = await response.json();
        throw new Error(errorData.detail || 'Annotation failed');
      }

      checkFilesStatus();
      fetchListingsData();
    } catch (err) {
      setError(err.message);
    } finally {
      setIsProcessing(false);
      setCurrentProcess(null);
    }
  };

  const handleQADecision = (listingId, accepted) => {
    setQaDecisions(prev => ({
      ...prev,
      [listingId]: accepted
    }));
  };

  const handleExportQA = async () => {
    try {
      setIsProcessing(true);
      setError(null);

      const decisions = Object.entries(qaDecisions).map(([listing_id, accepted]) => ({
        listing_id,
        accepted
      }));

      if (decisions.length === 0) {
        setError('No QA decisions made. Please accept or reject at least one listing.');
        setIsProcessing(false);
        return;
      }

      const response = await fetch(`${API_BASE}/qa/export`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({ decisions }),
      });

      if (!response.ok) {
        const errorData = await response.json();
        throw new Error(errorData.detail || 'QA export failed');
      }

      const data = await response.json();
      checkFilesStatus();
      
      // Auto-download the file
      handleDownload('output_with_QA.xlsx');
    } catch (err) {
      setError(err.message);
    } finally {
      setIsProcessing(false);
    }
  };

  const handleDownload = async (filename) => {
    try {
      const response = await fetch(`${API_BASE}/download/${filename}`);
      if (!response.ok) {
        throw new Error('Download failed');
      }
      const blob = await response.blob();
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      window.URL.revokeObjectURL(url);
      a.remove();
    } catch (err) {
      setError(err.message);
    }
  };

  const openLightbox = (images, index, listingId) => {
    setLightbox({ open: true, images, currentIndex: index, listingId });
  };

  const closeLightbox = () => {
    setLightbox({ open: false, images: [], currentIndex: 0, listingId: '' });
  };

  const nextImage = () => {
    setLightbox(prev => ({
      ...prev,
      currentIndex: (prev.currentIndex + 1) % prev.images.length
    }));
  };

  const prevImage = () => {
    setLightbox(prev => ({
      ...prev,
      currentIndex: (prev.currentIndex - 1 + prev.images.length) % prev.images.length
    }));
  };

  // Handle keyboard navigation in lightbox
  useEffect(() => {
    const handleKeyDown = (e) => {
      if (!lightbox.open) return;
      if (e.key === 'Escape') closeLightbox();
      if (e.key === 'ArrowRight') nextImage();
      if (e.key === 'ArrowLeft') prevImage();
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [lightbox.open]);

  const getStatusBadge = (status) => {
    switch (status) {
      case 'processing':
        return <span className="status-pill processing"><span className="pulse-dot"></span>Processing</span>;
      case 'completed':
        return <span className="status-pill completed">✓ Completed</span>;
      case 'error':
        return <span className="status-pill error">✗ Error</span>;
      case 'skipped':
        return <span className="status-pill skipped">⊘ Skipped</span>;
      default:
        return <span className="status-pill pending">◌ Pending</span>;
    }
  };

  const qaStats = {
    accepted: Object.values(qaDecisions).filter(v => v === true).length,
    rejected: Object.values(qaDecisions).filter(v => v === false).length,
    pending: listingsData.length - Object.keys(qaDecisions).length
  };

  return (
    <div className="app">
      <div className="background-pattern"></div>
      
      <header className="header">
        <div className="logo-container">
          <div className="logo-icon">
            <svg viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
              <path d="M12 2L2 7L12 12L22 7L12 2Z" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
              <path d="M2 17L12 22L22 17" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
              <path d="M2 12L12 17L22 12" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
            </svg>
          </div>
          <h1>Patch Team Automation</h1>
        </div>
        <p className="subtitle">Patch Team Listing Processor</p>
      </header>

      <main className="main-content">
        <div className="workflow-container">
          {/* Step 1: Upload */}
          <section className="workflow-step">
            <div className="step-header">
              <span className="step-number">1</span>
              <h2>Upload Listings</h2>
            </div>
            <div className="step-content">
              <div className="upload-area">
                <input
                  type="file"
                  id="file-input"
                  onChange={handleFileChange}
                  accept=".xlsx,.xls"
                  className="file-input"
                />
                <label htmlFor="file-input" className="file-label">
                  <div className="upload-icon">
                    <svg viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
                      <path d="M21 15V19C21 19.5304 20.7893 20.0391 20.4142 20.4142C20.0391 20.7893 19.5304 21 19 21H5C4.46957 21 3.96086 20.7893 3.58579 20.4142C3.21071 20.0391 3 19.5304 3 19V15" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
                      <polyline points="17,8 12,3 7,8" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
                      <line x1="12" y1="3" x2="12" y2="15" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
                    </svg>
                  </div>
                  <span className="upload-text">
                    {file ? file.name : 'Click to select Excel file'}
                  </span>
                  <span className="upload-hint">Supports .xlsx and .xls files</span>
                </label>
              </div>
              <button
                className={`btn btn-primary ${uploadStatus === 'uploading' ? 'loading' : ''}`}
                onClick={handleUpload}
                disabled={!file || isProcessing}
              >
                {uploadStatus === 'uploading' ? (
                  <>
                    <span className="spinner"></span>
                    Uploading...
                  </>
                ) : (
                  <>
                    <svg viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
                      <path d="M21 15V19C21 19.5304 20.7893 20.0391 20.4142 20.4142C20.0391 20.7893 19.5304 21 19 21H5C4.46957 21 3.96086 20.7893 3.58579 20.4142C3.21071 20.0391 3 19.5304 3 19V15" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
                      <polyline points="17,8 12,3 7,8" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
                      <line x1="12" y1="3" x2="12" y2="15" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
                    </svg>
                    Upload File
                  </>
                )}
              </button>
              {uploadStatus === 'success' && (
                <div className="status-badge success">
                  <svg viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
                    <polyline points="20,6 9,17 4,12" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
                  </svg>
                  File uploaded successfully
                </div>
              )}
            </div>
          </section>

          {/* Step 2: Scrape */}
          <section className="workflow-step">
            <div className="step-header">
              <span className="step-number">2</span>
              <h2>Scrape Data</h2>
            </div>
            <div className="step-content">
              <p className="step-description">
                Run the scraper to fetch listing data and download images.
              </p>
              <button
                className={`btn btn-secondary ${currentProcess === 'scraping' ? 'loading' : ''}`}
                onClick={handleScrape}
                disabled={isProcessing || !filesStatus['listings.xlsx']}
              >
                {currentProcess === 'scraping' ? (
                  <>
                    <span className="spinner"></span>
                    Scraping...
                  </>
                ) : (
                  <>
                    <svg viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
                      <circle cx="11" cy="11" r="8" stroke="currentColor" strokeWidth="2"/>
                      <line x1="21" y1="21" x2="16.65" y2="16.65" stroke="currentColor" strokeWidth="2" strokeLinecap="round"/>
                    </svg>
                    Start Scraping
                  </>
                )}
              </button>
              {filesStatus['output_with_categories.xlsx'] && (
                <button
                  className="btn btn-download"
                  onClick={() => handleDownload('output_with_categories.xlsx')}
                >
                  <svg viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
                    <path d="M21 15V19C21 19.5304 20.7893 20.0391 20.4142 20.4142C20.0391 20.7893 19.5304 21 19 21H5C4.46957 21 3.96086 20.7893 3.58579 20.4142C3.21071 20.0391 3 19.5304 3 19V15" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
                    <polyline points="7,10 12,15 17,10" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
                    <line x1="12" y1="15" x2="12" y2="3" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
                  </svg>
                  Download Scraped
                </button>
              )}
            </div>
          </section>

          {/* Step 3: Annotate */}
          <section className="workflow-step">
            <div className="step-header">
              <span className="step-number">3</span>
              <h2>Annotate Images</h2>
            </div>
            <div className="step-content">
              <p className="step-description">
                Run AI-powered image classification to categorize listings.
              </p>
              <button
                className={`btn btn-accent ${currentProcess === 'annotating' ? 'loading' : ''}`}
                onClick={handleAnnotate}
                disabled={isProcessing || !filesStatus['output_with_categories.xlsx']}
              >
                {currentProcess === 'annotating' ? (
                  <>
                    <span className="spinner"></span>
                    Annotating...
                  </>
                ) : (
                  <>
                    <svg viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
                      <rect x="3" y="3" width="18" height="18" rx="2" stroke="currentColor" strokeWidth="2"/>
                      <circle cx="8.5" cy="8.5" r="1.5" fill="currentColor"/>
                      <path d="M21 15L16 10L5 21" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
                    </svg>
                    Start Annotation
                  </>
                )}
              </button>
              {filesStatus['final_output.xlsx'] && (
                <button
                  className="btn btn-download"
                  onClick={() => handleDownload('final_output.xlsx')}
                >
                  <svg viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
                    <path d="M21 15V19C21 19.5304 20.7893 20.0391 20.4142 20.4142C20.0391 20.7893 19.5304 21 19 21H5C4.46957 21 3.96086 20.7893 3.58579 20.4142C3.21071 20.0391 3 19.5304 3 19V15" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
                    <polyline points="7,10 12,15 17,10" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
                    <line x1="12" y1="15" x2="12" y2="3" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
                  </svg>
                  Download Output
                </button>
              )}
            </div>
          </section>
        </div>

        {/* Error Display */}
        {error && (
          <div className="error-banner">
            <svg viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
              <circle cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="2"/>
              <line x1="15" y1="9" x2="9" y2="15" stroke="currentColor" strokeWidth="2" strokeLinecap="round"/>
              <line x1="9" y1="9" x2="15" y2="15" stroke="currentColor" strokeWidth="2" strokeLinecap="round"/>
            </svg>
            <span>{error}</span>
            <button onClick={() => setError(null)} className="error-close">×</button>
          </div>
        )}

        {/* QA Section */}
        {listingsData.length > 0 && filesStatus['final_output.xlsx'] && (
          <section className="qa-section">
            <div className="qa-header">
              <h2>
                <svg viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
                  <path d="M9 11L12 14L22 4" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
                  <path d="M21 12V19C21 19.5304 20.7893 20.0391 20.4142 20.4142C20.0391 20.7893 19.5304 21 19 21H5C4.46957 21 3.96086 20.7893 3.58579 20.4142C3.21071 20.0391 3 19.5304 3 19V5C3 4.46957 3.21071 3.96086 3.58579 3.58579C3.96086 3.21071 4.46957 3 5 3H16" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
                </svg>
                Quality Assurance
              </h2>
              <div className="qa-stats">
                <span className="qa-stat accepted">✓ {qaStats.accepted} Accepted</span>
                <span className="qa-stat rejected">✗ {qaStats.rejected} Rejected</span>
                <span className="qa-stat pending">◌ {qaStats.pending} Pending</span>
              </div>
              <button
                className="btn btn-qa-export"
                onClick={handleExportQA}
                disabled={isProcessing || Object.keys(qaDecisions).length === 0}
              >
                <svg viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
                  <path d="M21 15V19C21 19.5304 20.7893 20.0391 20.4142 20.4142C20.0391 20.7893 19.5304 21 19 21H5C4.46957 21 3.96086 20.7893 3.58579 20.4142C3.21071 20.0391 3 19.5304 3 19V15" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
                  <polyline points="7,10 12,15 17,10" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
                  <line x1="12" y1="15" x2="12" y2="3" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
                </svg>
                Export QA Results
              </button>
            </div>
          </section>
        )}

        {/* Listings Table */}
        <section className="table-section">
          <div className="table-header">
            <h2>
              <svg viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
                <rect x="3" y="3" width="18" height="18" rx="2" stroke="currentColor" strokeWidth="2"/>
                <line x1="3" y1="9" x2="21" y2="9" stroke="currentColor" strokeWidth="2"/>
                <line x1="9" y1="21" x2="9" y2="9" stroke="currentColor" strokeWidth="2"/>
              </svg>
              Listings Progress
            </h2>
            <span className="table-count">
              {listingsData.length > 0 ? `${listingsData.length} listings` : 'No data'}
            </span>
          </div>
          <div className="table-container">
            {listingsData.length === 0 ? (
              <div className="table-empty">
                <svg viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
                  <rect x="3" y="3" width="18" height="18" rx="2" stroke="currentColor" strokeWidth="2"/>
                  <line x1="3" y1="9" x2="21" y2="9" stroke="currentColor" strokeWidth="2"/>
                  <line x1="9" y1="21" x2="9" y2="9" stroke="currentColor" strokeWidth="2"/>
                </svg>
                <p>No listings data available. Upload a file and run the scraper to see listings here.</p>
              </div>
            ) : (
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Listing ID</th>
                    <th>Images</th>
                    <th>Scraped Categories</th>
                    <th>AI Annotation</th>
                    <th>Confidence</th>
                    {filesStatus['final_output.xlsx'] && <th>QA Action</th>}
                  </tr>
                </thead>
                <tbody>
                  {listingsData.map((listing, index) => (
                    <tr 
                      key={listing.listing_id || index} 
                      className={`row-${listing.status} ${qaDecisions[listing.listing_id] === true ? 'row-accepted' : ''} ${qaDecisions[listing.listing_id] === false ? 'row-rejected' : ''}`}
                    >
                      <td className="cell-id">{listing.listing_id}</td>
                      <td className="cell-images">
                        {listing.images && listing.images.length > 0 ? (
                          <div className="image-thumbnails">
                            {listing.images.slice(0, 3).map((img, imgIndex) => (
                              <img
                                key={imgIndex}
                                src={`${API_BASE}${img}`}
                                alt={`Listing ${listing.listing_id} - ${imgIndex + 1}`}
                                className="thumbnail"
                                onClick={() => openLightbox(listing.images, imgIndex, listing.listing_id)}
                              />
                            ))}
                            {listing.images.length > 3 && (
                              <span 
                                className="more-images"
                                onClick={() => openLightbox(listing.images, 0, listing.listing_id)}
                              >
                                +{listing.images.length - 3}
                              </span>
                            )}
                          </div>
                        ) : (
                          <span className="no-images">No images</span>
                        )}
                      </td>
                      <td className="cell-scraped">{listing.scraped_categories}</td>
                      <td className="cell-annotation">
                        {listing.status === 'processing' ? (
                          getStatusBadge('processing')
                        ) : listing.status === 'error' ? (
                          <div className="annotation-error">
                            {getStatusBadge('error')}
                            <span className="error-text">{listing.annotation}</span>
                          </div>
                        ) : listing.status === 'skipped' ? (
                          <div className="annotation-skipped">
                            {getStatusBadge('skipped')}
                            <span className="skipped-text">{listing.annotation}</span>
                          </div>
                        ) : listing.annotation ? (
                          <div className="annotation-complete">
                            <span className="annotation-text">{listing.annotation}</span>
                          </div>
                        ) : (
                          getStatusBadge('pending')
                        )}
                      </td>
                      <td className="cell-confidence">
                        {listing.status === 'completed' && listing.confidence_score > 0 ? (
                          <div className={`confidence-badge ${listing.confidence_score >= 80 ? 'high' : listing.confidence_score >= 50 ? 'medium' : 'low'}`}>
                            <span className="confidence-value">{listing.confidence_score}%</span>
                            <div className="confidence-bar">
                              <div className="confidence-fill" style={{ width: `${listing.confidence_score}%` }}></div>
                            </div>
                          </div>
                        ) : listing.status === 'processing' ? (
                          <span className="confidence-processing">—</span>
                        ) : (
                          <span className="confidence-na">—</span>
                        )}
                      </td>
                      {filesStatus['final_output.xlsx'] && (
                        <td className="cell-qa">
                          {listing.annotation && listing.status === 'completed' ? (
                            <div className="qa-buttons">
                              <button
                                className={`btn-qa btn-accept ${qaDecisions[listing.listing_id] === true ? 'active' : ''}`}
                                onClick={() => handleQADecision(listing.listing_id, true)}
                                title="Accept annotation"
                              >
                                <svg viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
                                  <polyline points="20,6 9,17 4,12" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
                                </svg>
                              </button>
                              <button
                                className={`btn-qa btn-reject ${qaDecisions[listing.listing_id] === false ? 'active' : ''}`}
                                onClick={() => handleQADecision(listing.listing_id, false)}
                                title="Reject annotation"
                              >
                                <svg viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
                                  <line x1="18" y1="6" x2="6" y2="18" stroke="currentColor" strokeWidth="2" strokeLinecap="round"/>
                                  <line x1="6" y1="6" x2="18" y2="18" stroke="currentColor" strokeWidth="2" strokeLinecap="round"/>
                                </svg>
                              </button>
                            </div>
                          ) : (
                            <span className="qa-na">—</span>
                          )}
                        </td>
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </section>
      </main>

      {/* Lightbox Modal */}
      {lightbox.open && (
        <div className="lightbox-overlay" onClick={closeLightbox}>
          <div className="lightbox-content" onClick={(e) => e.stopPropagation()}>
            <button className="lightbox-close" onClick={closeLightbox}>×</button>
            <div className="lightbox-header">
              <span className="lightbox-title">Listing {lightbox.listingId}</span>
              <span className="lightbox-counter">{lightbox.currentIndex + 1} / {lightbox.images.length}</span>
            </div>
            <div className="lightbox-image-container">
              <button className="lightbox-nav lightbox-prev" onClick={prevImage}>
                <svg viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
                  <polyline points="15,18 9,12 15,6" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
                </svg>
              </button>
              <img
                src={`${API_BASE}${lightbox.images[lightbox.currentIndex]}`}
                alt={`Image ${lightbox.currentIndex + 1}`}
                className="lightbox-image"
              />
              <button className="lightbox-nav lightbox-next" onClick={nextImage}>
                <svg viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
                  <polyline points="9,18 15,12 9,6" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
                </svg>
              </button>
            </div>
            <div className="lightbox-thumbnails">
              {lightbox.images.map((img, idx) => (
                <img
                  key={idx}
                  src={`${API_BASE}${img}`}
                  alt={`Thumbnail ${idx + 1}`}
                  className={`lightbox-thumb ${idx === lightbox.currentIndex ? 'active' : ''}`}
                  onClick={() => setLightbox(prev => ({ ...prev, currentIndex: idx }))}
                />
              ))}
            </div>
          </div>
        </div>
      )}

      <footer className="footer">
        <p>• Patch Team Automation System</p>
      </footer>
    </div>
  );
}

export default App;
