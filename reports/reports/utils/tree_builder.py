class TreeBuilder:
    @staticmethod
    def build_tree(records, is_store=False):
        """
        Builds a hierarchical tree from a list of shipment/dispatch records.
        Hierarchy for Agency/Trading: Salesperson -> Customer -> Supplier -> Shipment
        Hierarchy for Store: Salesperson -> Customer -> Dispatch
        """
        # We will group by salesperson first
        tree = []
        salesperson_nodes = {}
        
        # Keep track of unique IDs for parent nodes to avoid duplicate creation
        customer_nodes = {}
        supplier_nodes = {}
        
        for record in records:
            sp = record.get("salesperson") or "N/A"
            cust = record.get("customer") or "N/A"
            supp = record.get("supplier") or "N/A"
            
            # Determine if this specific record is store-related
            record_order_type = record.get("order_type")
            if record_order_type is not None:
                record_is_store = (record_order_type == 3)
            else:
                record_is_store = is_store
            
            # 1. Salesperson Level (Level 1)
            sp_key = f"sp_{sp}"
            if sp_key not in salesperson_nodes:
                sp_node = {
                    "id": sp_key,
                    "parent_id": None,
                    "level": 1,
                    "type": "salesperson",
                    "expanded": False,
                    "displayName": sp,
                    "salesperson": sp,
                    "totals": {
                        "total_invoice_amount": 0.0,
                        "total_commission_amount": 0.0,
                        "total_shipments": 0
                    },
                    "children": []
                }
                salesperson_nodes[sp_key] = sp_node
                tree.append(sp_node)
            else:
                sp_node = salesperson_nodes[sp_key]
                
            # 2. Customer Level (Level 2)
            cust_key = f"{sp_key}_cust_{cust}"
            if cust_key not in customer_nodes:
                cust_node = {
                    "id": cust_key,
                    "parent_id": sp_key,
                    "level": 2,
                    "type": "customer",
                    "expanded": False,
                    "displayName": cust,
                    "customer": cust,
                    "totals": {
                        "total_invoice_amount": 0.0,
                        "total_commission_amount": 0.0,
                        "total_shipments": 0
                    },
                    "children": []
                }
                customer_nodes[cust_key] = cust_node
                sp_node["children"].append(cust_node)
            else:
                cust_node = customer_nodes[cust_key]
                
            # 3. Supplier Level (Level 3 - Agency & Trading only) or Leaf Level
            inv_amt = float(record.get("invoice_amount") or 0.0)
            if record.get("commission_amount") is not None:
                comm_amt = float(record.get("commission_amount") or 0.0)
            else:
                comm_pct = float(record.get("commission") or 0.0)
                comm_amt = (inv_amt * comm_pct) / 100.0 if comm_pct else 0.0
            
            if record_is_store:
                # Store (Type 3): Dispatch is directly under Customer
                dispatch_node = {
                    "id": f"dispatch_{record.get('shipment_code')}_{record.get('order_code')}",
                    "parent_id": cust_key,
                    "level": 3,
                    "type": "dispatch",
                    "expanded": False,
                    "totals": {
                        "total_invoice_amount": inv_amt,
                        "total_commission_amount": comm_amt,
                        "total_shipments": 1
                    },
                    "children": []
                }
                # Merge all record fields into leaf node
                dispatch_node.update(record)
                cust_node["children"].append(dispatch_node)
                
                # Accumulate totals
                TreeBuilder._accumulate(sp_node, inv_amt, comm_amt)
                TreeBuilder._accumulate(cust_node, inv_amt, comm_amt)
            else:
                # Agency/Trading (Type 1 & 2): Supplier Level
                supp_key = f"{cust_key}_supp_{supp}"
                if supp_key not in supplier_nodes:
                    supp_node = {
                        "id": supp_key,
                        "parent_id": cust_key,
                        "level": 3,
                        "type": "supplier",
                        "expanded": False,
                        "displayName": supp,
                        "supplier": supp,
                        "totals": {
                            "total_invoice_amount": 0.0,
                            "total_commission_amount": 0.0,
                            "total_shipments": 0
                        },
                        "children": []
                    }
                    supplier_nodes[supp_key] = supp_node
                    cust_node["children"].append(supp_node)
                else:
                    supp_node = supplier_nodes[supp_key]
                    
                # 4. Shipment Level (Level 4 - Agency & Trading Leaf)
                shipment_node = {
                    "id": f"shipment_{record.get('shipment_code')}_{record.get('invoice_number')}",
                    "parent_id": supp_key,
                    "level": 4,
                    "type": "shipment",
                    "expanded": False,
                    "totals": {
                        "total_invoice_amount": inv_amt,
                        "total_commission_amount": comm_amt,
                        "total_shipments": 1
                    },
                    "children": []
                }
                # Merge all record fields into leaf node
                shipment_node.update(record)
                supp_node["children"].append(shipment_node)
                
                # Accumulate totals
                TreeBuilder._accumulate(sp_node, inv_amt, comm_amt)
                TreeBuilder._accumulate(cust_node, inv_amt, comm_amt)
                TreeBuilder._accumulate(supp_node, inv_amt, comm_amt)
                
        return tree

    @staticmethod
    def _accumulate(node, inv_amt, comm_amt):
        node["totals"]["total_invoice_amount"] += inv_amt
        node["totals"]["total_commission_amount"] += comm_amt
        node["totals"]["total_shipments"] += 1
