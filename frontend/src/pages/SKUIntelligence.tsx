import { useState, useEffect } from 'react';
import axios from 'axios';
import { 
  Search, Sparkles, RefreshCw, Info
} from 'lucide-react';
import { 
  AreaChart, Area, XAxis, YAxis, CartesianGrid, 
  Tooltip, ResponsiveContainer 
} from 'recharts';

interface SKUListItem {
  sku_id: string;
  sku_name: string;
  category: string;
  brand: string;
  selling_price: number;
  current_stock: number;
  status: string;
}

interface SKUDetail {
  sku_id: string;
  sku_name: string;
  category: string;
  brand: string;
  cost_price: number;
  selling_price: number;
  current_stock: number;
  warehouse_stock: number;
  forecast_demand_7d: number;
  forecast_demand_30d: number;
  forecast_demand_90d: number;
  health_status: string;
  stockout_risk_level: string;
  stockout_probability: number;
  recommended_action: string;
  recommendation_details: string;
  recommendation_metrics: Record<string, any>;
}

export const SKUIntelligence: React.FC = () => {
  const [searchTerm, setSearchTerm] = useState('');
  const [selectedSkuId, setSelectedSkuId] = useState<string | null>(null);
  const [skusList, setSkusList] = useState<SKUListItem[]>([]);
  const [skuDetail, setSkuDetail] = useState<SKUDetail | null>(null);
  const [isSearching, setIsSearching] = useState(false);
  const [isLoadingDetail, setIsLoadingDetail] = useState(false);

  // Initial list load
  useEffect(() => {
    fetchSKUs();
  }, []);

  const fetchSKUs = async (query = '') => {
    setIsSearching(true);
    try {
      const res = await axios.get(`http://localhost:8000/skus?query=${query}`);
      setSkusList(res.data);
      if (res.data.length > 0 && !selectedSkuId) {
        setSelectedSkuId(res.data[0].sku_id);
      }
    } catch (error) {
      console.error('Error listing SKUs:', error);
    } finally {
      setIsSearching(false);
    }
  };

  const handleSearchChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const val = e.target.value;
    setSearchTerm(val);
    fetchSKUs(val);
  };

  // Load selected SKU Details
  useEffect(() => {
    if (!selectedSkuId) return;

    const fetchDetail = async () => {
      setIsLoadingDetail(true);
      try {
        const res = await axios.get(`http://localhost:8000/sku/${selectedSkuId}`);
        setSkuDetail(res.data);
      } catch (error) {
        console.error('Error fetching SKU details:', error);
      } finally {
        setIsLoadingDetail(false);
      }
    };
    fetchDetail();
  }, [selectedSkuId]);

  // Status Badge Helper
  const getStatusBadge = (status: string) => {
    const styles: Record<string, string> = {
      HEALTHY: 'bg-emerald-500/10 text-emerald-400 border-emerald-500/30',
      OVERSTOCK: 'bg-yellow-500/10 text-yellow-400 border-yellow-500/30',
      UNDERSTOCK: 'bg-blue-500/10 text-blue-400 border-blue-500/30',
      'STOCKOUT RISK': 'bg-pink-500/10 text-pink-400 border-pink-500/30',
      'DEAD STOCK': 'bg-red-500/10 text-red-400 border-red-500/30'
    };
    return (
      <span className={`px-2.5 py-1 rounded-full text-xs font-semibold border ${styles[status] || 'bg-slate-800 text-slate-400'}`}>
        {status}
      </span>
    );
  };

  // Dynamic forecast data for chart
  const getForecastChartData = (detail: SKUDetail) => {
    // Generate simple linear curve representing the 7d, 30d, 90d trend
    const daily7 = detail.forecast_demand_7d / 7;
    const daily30 = detail.forecast_demand_30d / 30;
    const daily90 = detail.forecast_demand_90d / 90;

    return [
      { day: 'Day 1', demand: Number((daily7 * 0.9).toFixed(1)) },
      { day: 'Day 7', demand: Number((detail.forecast_demand_7d).toFixed(1)) },
      { day: 'Day 15', demand: Number((daily30 * 15).toFixed(1)) },
      { day: 'Day 30', demand: Number((detail.forecast_demand_30d).toFixed(1)) },
      { day: 'Day 60', demand: Number((daily90 * 60).toFixed(1)) },
      { day: 'Day 90', demand: Number((detail.forecast_demand_90d).toFixed(1)) },
    ];
  };

  return (
    <div className="grid grid-cols-1 xl:grid-cols-4 gap-8 h-full min-h-[500px]">
      {/* Left List Pane (1/4 width) */}
      <div className="xl:col-span-1 glass-panel rounded-2xl flex flex-col overflow-hidden max-h-[750px]">
        <div className="p-4 border-b border-slate-800">
          <div className="relative">
            <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
            <input
              type="text"
              placeholder="Search SKU ID or Name..."
              value={searchTerm}
              onChange={handleSearchChange}
              className="w-full pl-9 pr-4 py-2 text-xs rounded-xl glass-input"
            />
          </div>
        </div>

        <div className="flex-1 overflow-y-auto divide-y divide-slate-800/60">
          {isSearching ? (
            <div className="p-6 text-center text-xs text-slate-500">Searching SKUs...</div>
          ) : skusList.length > 0 ? (
            skusList.map((sku) => (
              <button
                key={sku.sku_id}
                onClick={() => setSelectedSkuId(sku.sku_id)}
                className={`w-full p-4 text-left transition-all hover:bg-slate-800/20 flex flex-col gap-1.5 ${
                  selectedSkuId === sku.sku_id ? 'bg-indigo-600/10 border-l-4 border-indigo-500' : ''
                }`}
              >
                <div className="flex justify-between items-start gap-2">
                  <span className="font-semibold text-xs text-indigo-400">{sku.sku_id}</span>
                  <span className="text-[10px] text-slate-500 uppercase font-medium">{sku.category}</span>
                </div>
                <p className="text-xs font-medium text-slate-200 truncate w-full">{sku.sku_name}</p>
                <div className="flex justify-between items-center mt-1">
                  <span className="text-xs text-slate-400 font-bold">${sku.selling_price}</span>
                  <span className={`text-[10px] font-semibold px-2 py-0.5 rounded ${
                    sku.status === 'HEALTHY' ? 'text-emerald-400 bg-emerald-500/10' :
                    sku.status === 'OVERSTOCK' ? 'text-yellow-400 bg-yellow-500/10' :
                    sku.status === 'UNDERSTOCK' ? 'text-blue-400 bg-blue-500/10' : 'text-red-400 bg-red-500/10'
                  }`}>
                    {sku.status}
                  </span>
                </div>
              </button>
            ))
          ) : (
            <div className="p-6 text-center text-xs text-slate-500">No matching SKUs found.</div>
          )}
        </div>
      </div>

      {/* Right Detail Pane (3/4 width) */}
      <div className="xl:col-span-3 h-full">
        {isLoadingDetail ? (
          <div className="glass-panel rounded-2xl h-[750px] flex items-center justify-center">
            <RefreshCw className="h-8 w-8 text-indigo-400 animate-spin" />
          </div>
        ) : skuDetail ? (
          <div className="space-y-6 max-h-[750px] overflow-y-auto pr-1">
            {/* Header Panel */}
            <div className="glass-panel p-6 rounded-2xl flex flex-col md:flex-row justify-between items-start md:items-center gap-4">
              <div>
                <div className="flex items-center gap-3">
                  <h2 className="text-xl font-bold text-slate-200">{skuDetail.sku_name}</h2>
                  {getStatusBadge(skuDetail.health_status)}
                </div>
                <p className="text-xs text-slate-400 mt-1">
                  SKU ID: <span className="text-indigo-400 font-semibold">{skuDetail.sku_id}</span> | 
                  Brand: <span className="text-slate-200 font-semibold">{skuDetail.brand}</span> | 
                  Category: <span className="text-slate-200 font-semibold">{skuDetail.category}</span>
                </p>
              </div>

              <div className="flex gap-4">
                <div className="text-right">
                  <p className="text-[10px] text-slate-500">Cost Price</p>
                  <p className="text-sm font-semibold">${skuDetail.cost_price}</p>
                </div>
                <div className="text-right">
                  <p className="text-[10px] text-slate-500">Selling Price</p>
                  <p className="text-sm font-semibold text-indigo-400">${skuDetail.selling_price}</p>
                </div>
                <div className="text-right">
                  <p className="text-[10px] text-slate-500">Gross Margin</p>
                  <p className="text-sm font-semibold text-emerald-400">
                    {(((skuDetail.selling_price - skuDetail.cost_price)/skuDetail.selling_price)*100).toFixed(1)}%
                  </p>
                </div>
              </div>
            </div>

            {/* Metrics and Forecast Section */}
            <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
              {/* Stock Levels */}
              <div className="glass-panel p-5 rounded-2xl flex flex-col justify-between h-44">
                <div>
                  <h3 className="text-xs font-semibold text-slate-400">Current Inventory</h3>
                  <div className="flex items-baseline gap-2 mt-4">
                    <span className="text-3xl font-extrabold text-slate-100">{skuDetail.current_stock}</span>
                    <span className="text-xs text-slate-500">Units on hand</span>
                  </div>
                </div>
                <div className="border-t border-slate-800/80 pt-3 flex justify-between text-xs text-slate-400">
                  <span>Warehouse Stock:</span>
                  <span className="font-semibold text-slate-200">{skuDetail.warehouse_stock} units</span>
                </div>
              </div>

              {/* Demand Projections */}
              <div className="glass-panel p-5 rounded-2xl flex flex-col justify-between h-44">
                <div>
                  <h3 className="text-xs font-semibold text-slate-400">Predicted Demand</h3>
                  <div className="grid grid-cols-3 gap-2 mt-4 text-center">
                    <div className="bg-slate-800/40 p-2 rounded-lg">
                      <p className="text-[9px] text-slate-500 font-bold uppercase">7 Days</p>
                      <p className="text-xs font-semibold text-indigo-300 mt-1">{skuDetail.forecast_demand_7d}</p>
                    </div>
                    <div className="bg-slate-800/40 p-2 rounded-lg">
                      <p className="text-[9px] text-slate-500 font-bold uppercase">30 Days</p>
                      <p className="text-xs font-semibold text-indigo-300 mt-1">{skuDetail.forecast_demand_30d}</p>
                    </div>
                    <div className="bg-slate-800/40 p-2 rounded-lg">
                      <p className="text-[9px] text-slate-500 font-bold uppercase">90 Days</p>
                      <p className="text-xs font-semibold text-indigo-300 mt-1">{skuDetail.forecast_demand_90d}</p>
                    </div>
                  </div>
                </div>
              </div>

              {/* Stockout Risk Level */}
              <div className="glass-panel p-5 rounded-2xl flex flex-col justify-between h-44">
                <div>
                  <h3 className="text-xs font-semibold text-slate-400">Stockout Risk Prediction</h3>
                  <div className="flex items-baseline gap-2 mt-4">
                    <span className={`text-2xl font-extrabold ${
                      skuDetail.stockout_risk_level === 'HIGH' ? 'text-pink-500' :
                      skuDetail.stockout_risk_level === 'MEDIUM' ? 'text-yellow-400' : 'text-emerald-400'
                    }`}>
                      {skuDetail.stockout_risk_level}
                    </span>
                    <span className="text-xs text-slate-500">Risk Level</span>
                  </div>
                </div>
                <div className="border-t border-slate-800/80 pt-3 flex justify-between text-xs text-slate-400">
                  <span>Stockout Probability:</span>
                  <span className="font-semibold text-slate-200">{(skuDetail.stockout_probability * 100).toFixed(1)}%</span>
                </div>
              </div>
            </div>

            {/* Recommendation Panel */}
            <div className="glass-panel p-6 rounded-2xl border-l-4 border-indigo-500 flex items-start gap-4">
              <div className="p-3 bg-indigo-500/10 rounded-xl text-indigo-400 shrink-0">
                <Sparkles className="h-6 w-6" />
              </div>
              <div className="space-y-2">
                <div className="flex items-center gap-2">
                  <h3 className="text-sm font-bold text-slate-200">AI-Powered Optimization Recommendation</h3>
                  <span className="text-[10px] text-indigo-400 bg-indigo-500/10 px-2 py-0.5 rounded-full font-bold">Action Plan</span>
                </div>
                <p className="text-sm font-bold text-slate-100">{skuDetail.recommended_action}</p>
                <p className="text-xs text-slate-400 leading-relaxed">{skuDetail.recommendation_details}</p>
                
                {Object.keys(skuDetail.recommendation_metrics).length > 0 && (
                  <div className="flex flex-wrap gap-4 mt-3 pt-3 border-t border-slate-800/60 text-xs">
                    {Object.entries(skuDetail.recommendation_metrics).map(([key, val]) => (
                      <div key={key} className="bg-slate-800/40 px-3 py-1.5 rounded-lg flex items-center gap-1.5">
                        <Info className="h-3 w-3 text-indigo-400" />
                        <span className="text-slate-500 capitalize">{key.replace(/_/g, ' ')}:</span>
                        <span className="font-semibold text-slate-300">
                          {typeof val === 'number' ? (key.includes('profit') || key.includes('revenue') ? `$${val.toLocaleString()}` : val.toLocaleString()) : String(val)}
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>

            {/* Chart showing demand growth */}
            <div className="glass-panel p-6 rounded-2xl flex flex-col justify-between">
              <div>
                <h3 className="text-xs font-semibold text-slate-300">90-Day Cumulative Demand Projections</h3>
                <p className="text-[10px] text-slate-500">Predictive growth trajectory compiled from historical sales velocity</p>
              </div>
              <div className="h-64 mt-6">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={getForecastChartData(skuDetail)} margin={{ top: 10, right: 10, left: -20, bottom: 0 }}>
                    <defs>
                      <linearGradient id="colorDemand" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="#6366f1" stopOpacity={0.4}/>
                        <stop offset="95%" stopColor="#6366f1" stopOpacity={0}/>
                      </linearGradient>
                    </defs>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                    <XAxis dataKey="day" stroke="#94a3b8" tick={{ fontSize: 10 }} />
                    <YAxis stroke="#94a3b8" tick={{ fontSize: 10 }} />
                    <Tooltip 
                      contentStyle={{ backgroundColor: '#0f172a', border: '1px solid #334155', borderRadius: '8px' }}
                      itemStyle={{ color: '#cbd5e1' }}
                    />
                    <Area type="monotone" dataKey="demand" name="Expected Sales Volume" stroke="#6366f1" strokeWidth={2} fillOpacity={1} fill="url(#colorDemand)" />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>
        ) : (
          <div className="glass-panel rounded-2xl h-[750px] flex items-center justify-center text-xs text-slate-500">
            No SKU data available.
          </div>
        )}
      </div>
    </div>
  );
};
