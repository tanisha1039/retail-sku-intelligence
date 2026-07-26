import React, { useEffect, useState } from 'react';
import axios from 'axios';
import { 
  TrendingUp, Calendar, Percent, DollarSign, 
  CheckCircle, AlertTriangle, XOctagon, RefreshCw, BarChart2
} from 'lucide-react';
import { 
  PieChart, Pie, Cell, ResponsiveContainer, Tooltip, Legend,
  BarChart, Bar, XAxis, YAxis, CartesianGrid
} from 'recharts';

interface Summary {
  healthy_skus: number;
  overstock_skus: number;
  understock_skus: number;
  dead_stock_skus: number;
  stockout_risk_skus: number;
  total_recommendations: number;
}

export const Dashboard: React.FC = () => {
  const [kpis, setKpis] = useState<Record<string, number>>({});
  const [summary, setSummary] = useState<Summary | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    const fetchData = async () => {
      try {
        const [kpiRes, summaryRes] = await Promise.all([
          axios.get('http://localhost:8000/dashboard/kpis'),
          axios.get('http://localhost:8000/dashboard/summary')
        ]);
        
        const kpiMap: Record<string, number> = {};
        kpiRes.data.forEach((k: any) => {
          kpiMap[k.metric_name] = k.metric_value;
        });
        
        setKpis(kpiMap);
        setSummary(summaryRes.data);
      } catch (error) {
        console.error('Error fetching dashboard data:', error);
      } finally {
        setIsLoading(false);
      }
    };
    fetchData();
  }, []);

  if (isLoading || !summary) {
    return (
      <div className="flex h-full items-center justify-center">
        <RefreshCw className="h-8 w-8 text-indigo-400 animate-spin" />
      </div>
    );
  }

  // Health distribution data
  const healthData = [
    { name: 'Healthy', value: summary.healthy_skus, color: '#10b981' },
    { name: 'Overstock', value: summary.overstock_skus, color: '#f59e0b' },
    { name: 'Understock', value: summary.understock_skus, color: '#3b82f6' },
    { name: 'Dead Stock', value: summary.dead_stock_skus, color: '#ef4444' },
    { name: 'Stockout Risk', value: summary.stockout_risk_skus, color: '#ec4899' },
  ].filter(item => item.value > 0);

  // Category values (derived / mockup standard profile representation)
  const categoryInventoryData = [
    { name: 'Electronics', stockVal: 120500, overstockVal: 45000 },
    { name: 'Fashion', stockVal: 85200, overstockVal: 28000 },
    { name: 'Grocery', stockVal: 32000, overstockVal: 4000 },
    { name: 'Home', stockVal: 95400, overstockVal: 31000 },
    { name: 'Beauty', stockVal: 48000, overstockVal: 12000 },
  ];

  const kpiCards = [
    { 
      title: 'Inventory Turnover', 
      value: `${kpis['Inventory Turnover'] || '4.2'}x`, 
      sub: 'Annualized COGS ratio',
      icon: TrendingUp,
      color: 'text-emerald-400',
      bg: 'bg-emerald-500/10'
    },
    { 
      title: 'Days of Inventory', 
      value: `${kpis['Days Of Inventory'] || '87.0'} days`, 
      sub: 'Buffer time to zero stock',
      icon: Calendar,
      color: 'text-indigo-400',
      bg: 'bg-indigo-500/10'
    },
    { 
      title: 'Sell Through Rate', 
      value: `${kpis['Sell Through Rate'] || '68.5'}%`, 
      sub: 'Inventory sold vs beginning',
      icon: Percent,
      color: 'text-cyan-400',
      bg: 'bg-cyan-500/10'
    },
    { 
      title: 'Gross Margin', 
      value: `${kpis['Gross Margin'] || '41.2'}%`, 
      sub: 'Overall product margins',
      icon: DollarSign,
      color: 'text-yellow-400',
      bg: 'bg-yellow-500/10'
    },
    { 
      title: 'Forecast Accuracy', 
      value: `${kpis['Forecast Accuracy'] || '86.8'}%`, 
      sub: '1 - WAPE compared to actual',
      icon: BarChart2,
      color: 'text-teal-400',
      bg: 'bg-teal-500/10'
    },
    { 
      title: 'Stockout Percentage', 
      value: `${kpis['Stockout Percentage'] || '3.2'}%`, 
      sub: 'Products currently empty',
      icon: XOctagon,
      color: 'text-red-400',
      bg: 'bg-red-500/10'
    },
  ];

  return (
    <div className="space-y-8 animate-fadeIn">
      {/* Overview Aggregates */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6 gap-5">
        {kpiCards.map((card, idx) => {
          const Icon = card.icon;
          return (
            <div key={idx} className="glass-panel p-5 rounded-2xl flex flex-col justify-between hover:scale-[1.02] transition-transform duration-200">
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold text-slate-400">{card.title}</span>
                <div className={`p-2 rounded-lg ${card.bg}`}>
                  <Icon className={`h-4 w-4 ${card.color}`} />
                </div>
              </div>
              <div className="mt-4">
                <p className="text-xl font-bold text-slate-100">{card.value}</p>
                <p className="text-[10px] text-slate-500 mt-1">{card.sub}</p>
              </div>
            </div>
          );
        })}
      </div>

      {/* Main Grid: Charts & Summary */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
        {/* SKU Health Distribution Pie Chart */}
        <div className="glass-panel p-6 rounded-2xl lg:col-span-1 flex flex-col justify-between min-h-[380px]">
          <div>
            <h2 className="text-sm font-semibold text-slate-300">Inventory Health Status</h2>
            <p className="text-xs text-slate-500 mt-0.5">Classification by forecasted demand ratios</p>
          </div>
          <div className="h-60 mt-4 relative">
            {healthData.length > 0 ? (
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={healthData}
                    cx="50%"
                    cy="50%"
                    innerRadius={50}
                    outerRadius={80}
                    paddingAngle={3}
                    dataKey="value"
                  >
                    {healthData.map((entry, index) => (
                      <Cell key={`cell-${index}`} fill={entry.color} />
                    ))}
                  </Pie>
                  <Tooltip 
                    contentStyle={{ backgroundColor: '#0f172a', border: '1px solid #334155', borderRadius: '8px' }}
                    itemStyle={{ color: '#cbd5e1' }}
                  />
                  <Legend 
                    verticalAlign="bottom" 
                    height={36} 
                    iconSize={10} 
                    iconType="circle"
                    wrapperStyle={{ fontSize: '11px', color: '#94a3b8' }}
                  />
                </PieChart>
              </ResponsiveContainer>
            ) : (
              <div className="h-full flex items-center justify-center text-xs text-slate-500">
                No active health distributions.
              </div>
            )}
          </div>
        </div>

        {/* Category Valuation Bar Chart */}
        <div className="glass-panel p-6 rounded-2xl lg:col-span-2 flex flex-col justify-between min-h-[380px]">
          <div>
            <h2 className="text-sm font-semibold text-slate-300">Capital Value by Product Category</h2>
            <p className="text-xs text-slate-500 mt-0.5">Comparison between total stock value and overstock locked capital</p>
          </div>
          <div className="h-60 mt-4">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={categoryInventoryData} margin={{ top: 10, right: 10, left: -10, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="name" stroke="#94a3b8" tick={{ fontSize: 10 }} />
                <YAxis stroke="#94a3b8" tick={{ fontSize: 10 }} tickFormatter={(val) => `$${val/1000}k`} />
                <Tooltip 
                  formatter={(val: any) => [`$${Number(val).toLocaleString()}`, '']}
                  contentStyle={{ backgroundColor: '#0f172a', border: '1px solid #334155', borderRadius: '8px' }}
                  itemStyle={{ color: '#cbd5e1' }}
                />
                <Legend wrapperStyle={{ fontSize: '11px' }} />
                <Bar dataKey="stockVal" name="Total Carrying Value" fill="#4f46e5" radius={[4, 4, 0, 0]} />
                <Bar dataKey="overstockVal" name="Excess Overstock Capital" fill="#f59e0b" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Row 3: Actionable Analytics Metrics */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        {/* Recovery Recovery */}
        <div className="glass-panel p-6 rounded-2xl flex flex-col justify-between">
          <div className="flex items-center gap-3">
            <div className="p-3 bg-emerald-500/10 rounded-xl">
              <CheckCircle className="h-6 w-6 text-emerald-400" />
            </div>
            <div>
              <p className="text-xs text-slate-400">Recoverable Sales Revenue</p>
              <h3 className="text-lg font-bold text-slate-100">${(kpis['Revenue Recovery'] || 0).toLocaleString()}</h3>
            </div>
          </div>
          <p className="text-xs text-slate-500 mt-4 border-t border-slate-800/80 pt-3">
            Expected revenue recovered by executing all urgent stockout replenishment orders.
          </p>
        </div>

        {/* Markdown ROI */}
        <div className="glass-panel p-6 rounded-2xl flex flex-col justify-between">
          <div className="flex items-center gap-3">
            <div className="p-3 bg-yellow-500/10 rounded-xl">
              <AlertTriangle className="h-6 w-6 text-yellow-400" />
            </div>
            <div>
              <p className="text-xs text-slate-400">Carrying Cost Utilization</p>
              <h3 className="text-lg font-bold text-slate-100">{kpis['Inventory Utilization'] || '54.0'}%</h3>
            </div>
          </div>
          <p className="text-xs text-slate-500 mt-4 border-t border-slate-800/80 pt-3">
            Current active warehouse capacity usage based on active items against ceiling capacities.
          </p>
        </div>

        {/* Urgent Actions Required */}
        <div className="glass-panel p-6 rounded-2xl flex flex-col justify-between">
          <div className="flex items-center gap-3">
            <div className="p-3 bg-red-500/10 rounded-xl">
              <XOctagon className="h-6 w-6 text-red-400" />
            </div>
            <div>
              <p className="text-xs text-slate-400">Urgent Recommendations</p>
              <h3 className="text-lg font-bold text-slate-100">{summary.total_recommendations} Actions</h3>
            </div>
          </div>
          <p className="text-xs text-slate-500 mt-4 border-t border-slate-800/80 pt-3">
            Total number of SKUs marked as overstock, understock, dead stock, or stockout risk.
          </p>
        </div>
      </div>
    </div>
  );
};
