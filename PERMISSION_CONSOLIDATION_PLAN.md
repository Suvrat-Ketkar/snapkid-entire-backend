1. 🔐 Authentication: get_current_user verifies JWT token
2. ⚡ Layer 1 (Fast): PermissionChecker checks "Can this role perform this action?" 
3. 🧠 Layer 2 (Smart): ValidationHelper checks "Can this user access this specific resource?"