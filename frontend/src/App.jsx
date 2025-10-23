// frontend/src/App.jsx
import React, { useState, useEffect, useMemo } from 'react';
import axios from 'axios';
import { LineChart, Line, PieChart, Pie, BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer, Cell } from 'recharts';
import { UploadCloud, Trash2, Loader2, CreditCard, Calendar, TrendingUp, BarChart3, Zap, ShoppingBag, IndianRupee, ListChecks, Download, AlertCircle } from 'lucide-react';

const API_URL = process.env.REACT_APP_API_URL || '/api';
const USER_ID = 'user_' + Math.random().toString(36).substr(2, 9);

const COLORS = ['#FF8042', '#00C49F', '#FFBB28', '#0088FE', '#AF19FF', '#FF6B9D'];
const RADIAN = Math.PI / 180;

const renderPieLabel = ({ cx, cy, midAngle, innerRadius, outerRadius, percent }) => {
  const radius = innerRadius + (outerRadius - innerRadius) * 0.5;
  const x = cx + radius * Math.cos(-midAngle * RADIAN);
  const y = cy + radius * Math.sin(-midAngle * RADIAN);
  return (
    <text x={x} y={y} fill="white" textAnchor={x > cx ? 'start' : 'end'} dominantBaseline="central" className="font-semibold text-xs">
      {`${(percent * 100).toFixed(0)}%`}
    </text>
  );
};

const Card = ({ title, icon: Icon, children, className = '' }) => (
  <div className={`bg-white p-6 rounded-xl shadow-lg border border-gray-200 ${className}`}>
    <h2 className="text-xl font-bold text-gray-800 mb-4 flex items-center">
      <Icon className="mr-2 text-indigo-600" size={20} />
      {title}
    </h2>
    {children}
  </div>
);

const App = () => {
  const [statements, setStatements] = useState([]);
  const [selectedIds, setSelectedIds] = useState([]);
  const [uploading, setUploading] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [currentPage, setCurrentPage] = useState('dashboard');
  
  useEffect(() => {
    loadStatements();
  }, []);
  
  const loadStatements = async () => {
    setLoading(true);
    try {
      const response = await axios.get(`${API_URL}/statements/${USER_ID}`);
      if (response.data.success) {
        setStatements(response.data.data);
        if (response.data.data.length > 0 && selectedIds.length === 0) {
          setSelectedIds([response.data.data[0].id]);
        }
      }
    } catch (err) {
      setError('Failed to load statements: ' + err.message);
    } finally {
      setLoading(false);
    }
  };
  
  const handleUpload = async (e) => {
    const file = e.target.files[0];
    if (!file) return;
    
    if (!file.name.toLowerCase().endsWith('.pdf')) {
      setError('Please upload a PDF file');
      return;
    }
    
    setUploading(true);
    setError(null);
    
    try {
      const formData = new FormData();
      formData.append('file', file);
      formData.append('user_id', USER_ID);
      
      const response = await axios.post(`${API_URL}/parse`, formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
        timeout: 120000
      });
      
      if (response.data.success) {
        await loadStatements();
        setSelectedIds([response.data.data.id]);
      } else {
        setError(response.data.error || 'Upload failed');
      }
    } catch (err) {
      setError(`Upload failed: ${err.response?.data?.error || err.message}`);
    } finally {
      setUploading(false);
      e.target.value = null;
    }
  };
  
  const handleDelete = async (id) => {
    try {
      await axios.delete(`${API_URL}/statement/${id}`);
      await loadStatements();
      setSelectedIds(prev => prev.filter(sid => sid !== id));
    } catch (err) {
      setError('Failed to delete: ' + err.message);
    }
  };
  
  const handleExport = () => {
    if (selectedIds.length === 0) {
      setError('Select statements to export');
      return;
    }
    
    const selected = statements.filter(s => selectedIds.includes(s.id));
    const uniqueBanks = new Set(selected.map(s => s.issuer));
    
    let csv = '';
    
    if (uniqueBanks.size > 1) {
      csv += '--- COMBINED TRANSACTIONS ---\n';
      csv += 'Bank,Card,Date,Description,Category,Amount\n';
      selected.forEach(s => {
        if (s.transactions) {
          s.transactions.forEach(t => {
            csv += `${s.issuer},${s.cardNumber},${t.date},"${t.description}",${t.category},${t.amount}\n`;
          });
        }
      });
      csv += '\n';
    }
    
    csv += '--- INDIVIDUAL STATEMENTS ---\n';
    selected.forEach(s => {
      csv += `\nBank:,${s.issuer}\n`;
      csv += `Card:,${s.cardNumber}\n`;
      csv += `Date:,${s.statementDate}\n`;
      csv += `Total Due:,${s.totalDue}\n`;
      csv += `Min Due:,${s.minDue}\n`;
      csv += `Rewards:,${s.rewardPoints}\n\n`;
      if (s.transactions) {
        csv += 'Date,Description,Category,Amount\n';
        s.transactions.forEach(t => {
          csv += `${t.date},"${t.description}",${t.category},${t.amount}\n`;
        });
      }
      csv += '\n';
    });
    
    const blob = new Blob([csv], { type: 'text/csv' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `statements_${new Date().toISOString().slice(0,10)}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };
  
  const [transactions, setTransactions] = useState([]);
  
  useEffect(() => {
    const fetchTransactions = async () => {
      const allTransactions = [];
      for (const id of selectedIds) {
        try {
          const response = await axios.get(`${API_URL}/statement/${id}/transactions`);
          if (response.data.success) {
            const statement = statements.find(s => s.id === id);
            allTransactions.push(...response.data.data.map(t => ({
              ...t,
              source: `${statement.issuer} (${statement.cardNumber})`
            })));
          }
        } catch (err) {
          console.error('Failed to fetch transactions:', err);
        }
      }
      setTransactions(allTransactions.sort((a, b) => new Date(b.date) - new Date(a.date)));
    };
    
    if (selectedIds.length > 0) {
      fetchTransactions();
    }
  }, [selectedIds]);
  
  const categoryData = useMemo(() => {
    const agg = {};
    transactions
      .filter(t => t.amount < 0)
      .forEach(t => {
        agg[t.category] = (agg[t.category] || 0) + Math.abs(t.amount);
      });
    return Object.entries(agg)
      .map(([name, value]) => ({ name, value: parseFloat(value.toFixed(2)) }))
      .sort((a, b) => b.value - a.value);
  }, [transactions]);
  
  const trendData = useMemo(() => {
    return statements
      .map(s => ({
        date: s.statementDate,
        totalDue: parseFloat(s.totalDue),
        minDue: parseFloat(s.minDue)
      }))
      .sort((a, b) => new Date(a.date) - new Date(b.date));
  }, [statements]);
  
  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-gray-50">
        <Loader2 className="animate-spin text-indigo-600" size={48} />
      </div>
    );
  }
  
  return (
    <div className="min-h-screen bg-gradient-to-br from-gray-50 to-gray-100 p-4 sm:p-8">
      <header className="text-center mb-8">
        <h1 className="text-4xl font-extrabold text-gray-900 flex items-center justify-center mb-2">
          <CreditCard className="mr-3 text-indigo-600" size={36} />
          Fin-Insight Platform
        </h1>
        <p className="text-gray-600">Credit Card Financial Intelligence</p>
        <p className="text-xs text-gray-400 mt-1">User: {USER_ID}</p>
        
        <div className="flex justify-center gap-4 mt-6">
          <button
            onClick={() => setCurrentPage('dashboard')}
            className={`px-6 py-2 rounded-full font-semibold transition-all ${
              currentPage === 'dashboard' 
                ? 'bg-indigo-600 text-white shadow-lg' 
                : 'bg-white text-gray-700 hover:bg-gray-100'
            }`}
          >
            <BarChart3 className="inline w-4 h-4 mr-2" />
            Dashboard
          </button>
          <button
            onClick={() => setCurrentPage('insights')}
            disabled={statements.length === 0}
            className={`px-6 py-2 rounded-full font-semibold transition-all ${
              currentPage === 'insights' && statements.length > 0
                ? 'bg-indigo-600 text-white shadow-lg' 
                : 'bg-white text-gray-700 hover:bg-gray-100 disabled:opacity-50 disabled:cursor-not-allowed'
            }`}
          >
            <Zap className="inline w-4 h-4 mr-2" />
            AI Insights
          </button>
        </div>
      </header>
      
      {error && (
        <div className="max-w-4xl mx-auto mb-6 bg-red-50 border-l-4 border-red-500 p-4 rounded">
          <div className="flex items-center">
            <AlertCircle className="text-red-500 mr-2" size={20} />
            <p className="text-red-700 font-medium">{error}</p>
            <button onClick={() => setError(null)} className="ml-auto text-red-500 hover:text-red-700">✕</button>
          </div>
        </div>
      )}
      
      {currentPage === 'dashboard' && (
        <>
          <div className="max-w-6xl mx-auto mb-8">
            <label className={`block border-4 border-dashed rounded-xl p-10 text-center cursor-pointer transition-all ${
              uploading ? 'border-indigo-400 bg-indigo-50' : 'border-gray-300 hover:border-indigo-500 hover:bg-white'
            }`}>
              {uploading ? (
                <div className="flex items-center justify-center text-indigo-600">
                  <Loader2 className="animate-spin mr-3" size={24} />
                  Processing Statement...
                </div>
              ) : (
                <>
                  <UploadCloud className="w-12 h-12 text-indigo-500 mx-auto mb-3" />
                  <p className="text-xl font-semibold text-gray-700">Upload Credit Card Statement</p>
                  <p className="text-sm text-gray-500 mt-1">PDF format supported • Max 16MB</p>
                </>
              )}
              <input type="file" accept=".pdf" onChange={handleUpload} disabled={uploading} className="hidden" />
            </label>
          </div>
          
          {statements.length === 0 ? (
            <div className="text-center py-20">
              <CreditCard className="w-16 h-16 text-gray-400 mx-auto mb-4" />
              <p className="text-xl text-gray-500">Upload your first statement to begin</p>
            </div>
          ) : (
            <div className="max-w-6xl mx-auto grid grid-cols-1 lg:grid-cols-3 gap-6">
              <Card title="Spending Breakdown" icon={PieChart} className="lg:col-span-1">
                <div className="mb-4 max-h-48 overflow-y-auto border rounded p-3 space-y-2">
                  <div className="flex justify-between items-center pb-2 border-b">
                    <span className="text-sm font-medium text-gray-700">Select Statements</span>
                    <button
                      onClick={() => setSelectedIds(selectedIds.length === statements.length ? [] : statements.map(s => s.id))}
                      className="text-xs text-indigo-600 hover:text-indigo-800"
                    >
                      {selectedIds.length === statements.length ? 'Clear' : 'All'}
                    </button>
                  </div>
                  {statements.map(s => (
                    <label key={s.id} className="flex items-center space-x-2 cursor-pointer hover:bg-gray-50 p-1 rounded">
                      <input
                        type="checkbox"
                        checked={selectedIds.includes(s.id)}
                        onChange={() => setSelectedIds(prev =>
                          prev.includes(s.id) ? prev.filter(id => id !== s.id) : [...prev, s.id]
                        )}
                        className="rounded text-indigo-600"
                      />
                      <span className="text-sm text-gray-600">{s.issuer} - {s.statementDate}</span>
                    </label>
                  ))}
                </div>
                
                <div className="flex justify-between items-center mb-4">
                  <span className="text-sm text-gray-600">{selectedIds.length} selected</span>
                  <button
                    onClick={handleExport}
                    disabled={selectedIds.length === 0}
                    className="px-3 py-1 bg-green-500 text-white rounded-full text-xs font-semibold hover:bg-green-600 disabled:bg-gray-300 disabled:cursor-not-allowed flex items-center"
                  >
                    <Download size={14} className="mr-1" /> Export
                  </button>
                </div>
                
                <div className="h-64">
                  {categoryData.length > 0 ? (
                    <ResponsiveContainer width="100%" height="100%">
                      <PieChart>
                        <Pie
                          data={categoryData}
                          dataKey="value"
                          nameKey="name"
                          cx="50%"
                          cy="50%"
                          outerRadius={80}
                          label={renderPieLabel}
                          labelLine={false}
                        >
                          {categoryData.map((entry, i) => (
                            <Cell key={i} fill={COLORS[i % COLORS.length]} />
                          ))}
                        </Pie>
                        <Tooltip formatter={(v) => `₹${v.toLocaleString('en-IN')}`} />
                      </PieChart>
                    </ResponsiveContainer>
                  ) : (
                    <p className="text-center text-gray-400 py-12">Select statements to view breakdown</p>
                  )}
                </div>
              </Card>
              
              <Card title="Payment Trends" icon={TrendingUp} className="lg:col-span-2">
                <div className="h-64">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={trendData}>
                      <CartesianGrid strokeDasharray="3 3" />
                      <XAxis dataKey="date" angle={-15} textAnchor="end" height={60} />
                      <YAxis tickFormatter={(v) => `₹${(v/1000).toFixed(0)}k`} />
                      <Tooltip formatter={(v) => `₹${v.toLocaleString('en-IN')}`} />
                      <Legend />
                      <Line type="monotone" dataKey="totalDue" stroke="#8884d8" name="Total Due" strokeWidth={2} />
                      <Line type="monotone" dataKey="minDue" stroke="#82ca9d" name="Min Due" strokeWidth={2} />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              </Card>
              
              <Card title="Statements" icon={Calendar} className="lg:col-span-3">
                <div className="overflow-x-auto">
                  <table className="min-w-full">
                    <thead className="bg-gray-50">
                      <tr>
                        <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase">Bank</th>
                        <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase">Date</th>
                        <th className="px-4 py-3 text-right text-xs font-medium text-gray-500 uppercase">Total Due</th>
                        <th className="px-4 py-3 text-right text-xs font-medium text-gray-500 uppercase">Min Due</th>
                        <th className="px-4 py-3 text-right text-xs font-medium text-gray-500 uppercase">Rewards</th>
                        <th className="px-4 py-3 text-right text-xs font-medium text-gray-500 uppercase">Action</th>
                      </tr>
                    </thead>
                    <tbody className="bg-white divide-y divide-gray-200">
                      {statements.map(s => (
                        <tr key={s.id} className="hover:bg-gray-50">
                          <td className="px-4 py-3 text-sm font-medium">{s.issuer} ({s.cardNumber})</td>
                          <td className="px-4 py-3 text-sm text-gray-500">{s.statementDate}</td>
                          <td className="px-4 py-3 text-sm text-right font-semibold">₹{parseFloat(s.totalDue).toLocaleString('en-IN')}</td>
                          <td className="px-4 py-3 text-sm text-right text-red-600">₹{parseFloat(s.minDue).toLocaleString('en-IN')}</td>
                          <td className="px-4 py-3 text-sm text-right text-green-600">{s.rewardPoints} pts</td>
                          <td className="px-4 py-3 text-right">
                            <button
                              onClick={() => handleDelete(s.id)}
                              className="text-red-600 hover:text-red-800 p-1 rounded hover:bg-red-50"
                            >
                              <Trash2 size={16} />
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </Card>
              
              <Card title="Transactions" icon={ListChecks} className="lg:col-span-3">
                <div className="max-h-96 overflow-y-auto">
                  {transactions.length === 0 ? (
                    <p className="text-center text-gray-400 py-8">Select statements to view transactions</p>
                  ) : (
                    <table className="min-w-full">
                      <thead className="sticky top-0 bg-gray-100 z-10">
                        <tr>
                          <th className="px-4 py-2 text-left text-xs font-medium text-gray-500 uppercase">Date</th>
                          <th className="px-4 py-2 text-left text-xs font-medium text-gray-500 uppercase">Description</th>
                          <th className="px-4 py-2 text-left text-xs font-medium text-gray-500 uppercase">Category</th>
                          <th className="px-4 py-2 text-right text-xs font-medium text-gray-500 uppercase">Amount</th>
                          <th className="px-4 py-2 text-left text-xs font-medium text-gray-500 uppercase">Source</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-gray-200">
                        {transactions.map((t, i) => (
                          <tr key={i} className={t.amount > 0 ? 'bg-green-50' : 'hover:bg-gray-50'}>
                            <td className="px-4 py-2 text-sm text-gray-500">{t.date}</td>
                            <td className="px-4 py-2 text-sm font-medium">{t.description}</td>
                            <td className="px-4 py-2 text-sm">
                              <span className="px-2 py-1 text-xs font-semibold rounded-full bg-blue-100 text-blue-800">
                                {t.category}
                              </span>
                            </td>
                            <td className={`px-4 py-2 text-sm text-right font-mono ${t.amount > 0 ? 'text-green-600' : 'text-red-600'}`}>
                              {t.amount > 0 ? '+' : ''}₹{Math.abs(t.amount).toLocaleString('en-IN')}
                            </td>
                            <td className="px-4 py-2 text-xs text-gray-400">{t.source}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  )}
                </div>
              </Card>
            </div>
          )}
        </>
      )}
      
      {currentPage === 'insights' && statements.length > 0 && (
        <div className="max-w-6xl mx-auto">
          <MLInsightsComponent statements={statements} categoryData={categoryData} trendData={trendData} />
        </div>
      )}
      
      <footer className="text-center text-xs text-gray-500 mt-12 pb-4">
        <p>Fin-Insight Platform v1.0 | Secure Financial Intelligence</p>
        <p className="mt-1">Powered by AI & Machine Learning</p>
      </footer>
    </div>
  );
};

const MLInsightsComponent = ({ statements, categoryData, trendData }) => {
  const [mlAnalysis, setMlAnalysis] = useState(null);
  const [loading, setLoading] = useState(false);
  
  useEffect(() => {
    fetchMLAnalysis();
  }, [statements]);
  
  const fetchMLAnalysis = async () => {
    setLoading(true);
    try {
      // Simulate ML analysis (replace with real API call)
      await new Promise(resolve => setTimeout(resolve, 1500));
      
      // Local calculation fallback
      const prediction = trendData.length >= 2 ? {
        predicted_amount: (trendData[trendData.length - 1].totalDue * 1.05).toFixed(2),
        confidence_score: 75,
        trend: 'increasing',
        last_actual: trendData[trendData.length - 1].totalDue
      } : null;
      
      const topCategory = categoryData[0] || { name: 'Shopping', value: 0 };
      const total = categoryData.reduce((sum, d) => sum + d.value, 0);
      const topPercentage = total > 0 ? (topCategory.value / total * 100) : 0;
      
      const highRisk = statements.some(s => s.riskScore >= 8);
      
      setMlAnalysis({
        payment_prediction: prediction,
        anomaly_detection: {
          anomalies_detected: topPercentage > 40,
          top_category: topCategory.name,
          top_category_percentage: topPercentage.toFixed(1),
          message: topPercentage > 40 
            ? `High concentration in ${topCategory.name} (${topPercentage.toFixed(1)}%). Consider diversifying.`
            : 'Spending is well-diversified across categories.'
        },
        risk_assessment: {
          risk_level: highRisk ? 'High' : statements.length >= 3 ? 'Low' : 'Insufficient Data',
          color: highRisk ? 'red' : statements.length >= 3 ? 'green' : 'yellow',
          recommendation: highRisk 
            ? 'Pay more than minimum due. Consider debt consolidation.'
            : 'Maintain current payment habits. Keep utilization low.'
        },
        recommendations: {
          recommendation_count: 2,
          recommendations: [
            {
              type: 'card_upgrade',
              title: `Optimize Rewards for ${topCategory.name}`,
              message: `Your highest spend is in ${topCategory.name}. Consider premium cards with higher rewards in this category.`
            }
          ]
        }
      });
    } catch (err) {
      console.error('ML Analysis error:', err);
    } finally {
      setLoading(false);
    }
  };
  
  if (loading) {
    return (
      <div className="flex items-center justify-center py-12">
        <Loader2 className="animate-spin text-indigo-600" size={48} />
        <span className="ml-3 text-gray-600">Analyzing with AI...</span>
      </div>
    );
  }
  
  if (!mlAnalysis) return null;
  
  const { payment_prediction, anomaly_detection, risk_assessment, recommendations } = mlAnalysis;
  
  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        <Card title="Credit Risk" icon={IndianRupee}>
          <div className={`p-4 rounded-xl text-center mb-3 ${
            risk_assessment.color === 'red' ? 'bg-red-100 text-red-700' :
            risk_assessment.color === 'yellow' ? 'bg-yellow-100 text-yellow-700' :
            'bg-green-100 text-green-700'
          }`}>
            <p className="text-lg font-bold">{risk_assessment.risk_level}</p>
          </div>
          <p className="text-sm text-gray-700">{risk_assessment.recommendation}</p>
        </Card>
        
        <Card title="Spending Pattern" icon={ShoppingBag}>
          <div className={`p-4 rounded-xl text-center mb-3 ${
            anomaly_detection.anomalies_detected ? 'bg-red-100 text-red-700' : 'bg-green-100 text-green-700'
          }`}>
            <p className="text-lg font-bold">{anomaly_detection.anomalies_detected ? '⚠️ Alert' : '✓ Normal'}</p>
          </div>
          <p className="text-sm text-gray-700">{anomaly_detection.message}</p>
        </Card>
        
        <Card title="Optimization Tip" icon={TrendingUp}>
          <div className="p-4 rounded-xl text-center mb-3 bg-indigo-100 text-indigo-700">
            <p className="text-lg font-bold">Card Recommendation</p>
          </div>
          <p className="text-sm text-gray-700">
            Top spend: {anomaly_detection.top_category}. Consider cards with higher rewards in this category.
          </p>
        </Card>
      </div>
      
      {payment_prediction && (
        <Card title="Next Month Prediction" icon={BarChart3}>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={[
                { name: 'Last Month', value: parseFloat(payment_prediction.last_actual) },
                { name: 'Predicted', value: parseFloat(payment_prediction.predicted_amount) }
              ]}>
                <CartesianGrid strokeDasharray="3 3" />
                <XAxis dataKey="name" />
                <YAxis tickFormatter={(v) => `₹${(v/1000).toFixed(0)}k`} />
                <Tooltip formatter={(v) => `₹${v.toLocaleString('en-IN')}`} />
                <Bar dataKey="value">
                  {[0, 1].map((i) => (
                    <Cell key={i} fill={i === 0 ? '#0088FE' : '#FFBB28'} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
          <p className="text-center text-sm mt-3 text-gray-600">
            Predicted due: ₹{parseFloat(payment_prediction.predicted_amount).toLocaleString('en-IN')}
          </p>
          <p className="text-center text-xs text-gray-500 mt-1">
            Confidence: {payment_prediction.confidence_score}% • Trend: {payment_prediction.trend}
          </p>
        </Card>
      )}
      
      {recommendations.recommendations.length > 0 && (
        <Card title="Personalized Recommendations" icon={Zap}>
          <div className="space-y-4">
            {recommendations.recommendations.map((rec, idx) => (
              <div key={idx} className="p-4 bg-indigo-50 rounded-lg border border-indigo-200">
                <h3 className="font-semibold text-indigo-900 mb-2">{rec.title}</h3>
                <p className="text-sm text-indigo-700">{rec.message}</p>
              </div>
            ))}
          </div>
        </Card>
      )}
    </div>
  );
};

export default App;