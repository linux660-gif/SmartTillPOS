import Home from "./Components/UI/Home/Home";
import Dashboard from "./Components/UI/Dashboard/Dashboard";
import Inventory from "./Components/UI/Inventory/Inventory";
import Suppliers from "./Components/UI/Suppliers/Suppliers";
import Reports from "./Components/UI/Reports/Reports";
import POS from "./Components/UI/POS/POS";
import Employees from "./Components/UI/Employees/Employees";
import Settings from "./Components/UI/Settings/Settings";


export default function App() {
  return (
    <div>
      <Home/>
      <Dashboard/>
      <Inventory/>
      <Suppliers/>
      <Reports/>
      <POS/>
      <Employees/>
      <Settings/>
    </div>
  );
}