import Home from "./Components/UI/Home/Home";
import Dashboard from "./Components/UI/Dashboard/Dashboard";
import Inventory from "./Components/UI/Inventory/Inventory";
import Suppliers from "./Components/UI/Suppliers/Suppliers";
import Reports from "./Components/UI/Reports/Reports";
import POS from "./Components/UI/POS/POS";
import Employees from "./Components/UI/Employees/Employees";
import Settings from "./Components/UI/Settings/Settings";

import { useState } from "react";

import './App.css'

type Page='home'|'dashboard'|'employees'|'inventory'|'suppliers'|'reports'|'pos'|'settings'

export default function App() {
  const [isOpen, setIsOpen] = useState(false);
  const [page, setPage] = useState<Page>('home');

  const closeNav = () => setIsOpen(false);

  const renderPage = () =>{
    if (page ==='dashboard') return<Dashboard />
    if (page ==='employees') return<Employees />
    if (page ==='inventory') return<Inventory />
    if (page ==='pos') return<POS />
    if (page ==='reports') return<Reports />
    if (page ==='suppliers') return<Suppliers />
    if (page ==='settings') return<Settings />
    return<Home />
  }
  
  return (
    <div>
    <div className="sidenav" style={{ width:isOpen ?'250px':'0'}}>
          <button className="closebtn" onClick={closeNav}>✖</button>
          <button onClick={() => setPage('home')}>Home</button>
          <button onClick={() => setPage('dashboard')}>Dashboard</button>
          <button onClick={() => setPage('employees')}>Employees</button>
          <button onClick={() => setPage('inventory')}>Inventory</button>
          <button onClick={() => setPage('pos')}>POS</button>
          <button onClick={() => setPage('reports')}>Reports</button>
          <button onClick={() => setPage('suppliers')}>Suppliers</button>
          <button onClick={() => setPage('settings')}>Settings</button>
        </div>

      <div className="topbar">
        <span className="open-btn" onClick={() => setIsOpen(true)}>&#9776;Open</span>
     </div>
     <div className="main">
        {renderPage()}
      </div>
    </div>
);
}

