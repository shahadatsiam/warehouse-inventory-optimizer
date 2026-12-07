
#include <ctype.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>


#define MAX_ITEMS 50
#define MAX_NAME_LEN 40
#define MAX_CAPACITY 5000

typedef struct {
  int id;
  char name[MAX_NAME_LEN];
  int weight; // Storage units required
  int profit; // Net profit in dollars
} Product;

// Function Prototypes
void clearInputBuffer(void);
int getValidInt(const char *prompt, int min, int max);
void getValidString(const char *prompt, char *buffer, int maxLen);
int isDuplicateName(Product items[], int count, const char *name);
void loadSampleData(Product items[], int *count, int *capacity);
void addProduct(Product items[], int *count);
void displayInventory(Product items[], int count, int capacity);
void solveDP(Product items[], int count, int capacity, int *outProfit,
             int *outWeight, int selected[]);
void solveGreedy(Product items[], int count, int capacity, int *outProfit,
                 int *outWeight, int selected[]);
void runOptimization(Product items[], int count, int capacity, int compareMode);
void printJsonString(const char *s);
int readLineTrimmed(char *buffer, int maxLen);
int runSolveJsonMode(void);

int main(int argc, char *argv[]) {
  if (argc >= 2 && strcmp(argv[1], "--solve-json") == 0) {
    return runSolveJsonMode();
  }

  Product inventory[MAX_ITEMS];
  int itemCount = 0;
  int warehouseCapacity = 0;
  int choice;

  printf("\n");
  printf("        WAREHOUSE INVENTORY OPTIMIZER (0/1 KNAPSACK)        \n");
  printf("\n");

  warehouseCapacity = getValidInt(
      "Enter initial Warehouse Storage Capacity (1 - 5000 units): ", 1,
      MAX_CAPACITY);

  while (1) {
    printf("\n------------------------------------------------------------\n");
    printf("Current Capacity: %d units | Products Loaded: %d/%d\n",
           warehouseCapacity, itemCount, MAX_ITEMS);
    printf("------------------------------------------------------------\n");
    printf("1. Add a Product\n");
    printf("2. Load Preset Scenario (Demonstrates Greedy vs DP Trap)\n");
    printf("3. View Current Product Catalog\n");
    printf("4. Update Warehouse Capacity\n");
    printf("5. Optimize Inventory (Dynamic Programming - Optimal)\n");
    printf("6. Comparison Mode (Dynamic Programming vs. Greedy)\n");
    printf("7. Clear All Inventory\n");
    printf("0. Exit\n");
    printf("------------------------------------------------------------\n");

    choice = getValidInt("Select an option: ", 0, 7);

    switch (choice) {
    case 1:
      addProduct(inventory, &itemCount);
      break;
    case 2:
      loadSampleData(inventory, &itemCount, &warehouseCapacity);
      break;
    case 3:
      displayInventory(inventory, itemCount, warehouseCapacity);
      break;
    case 4:
      warehouseCapacity = getValidInt(
          "Enter new Warehouse Capacity (1 - 5000): ", 1, MAX_CAPACITY);
      printf("[OK] Capacity updated to %d units.\n", warehouseCapacity);
      break;
    case 5:
      runOptimization(inventory, itemCount, warehouseCapacity, 0);
      break;
    case 6:
      runOptimization(inventory, itemCount, warehouseCapacity, 1);
      break;
    case 7:
      itemCount = 0;
      printf("[OK] Inventory cleared.\n");
      break;
    case 0:
      printf("Exiting Warehouse Inventory Optimizer. Goodbye!\n");
      return 0;
    }
  }
}

/* Clears leftover characters from standard input */
void clearInputBuffer(void) {
  int c;
  while ((c = getchar()) != '\n' && c != EOF)
    ;
}

/* Safe integer input with bounds checking */
int getValidInt(const char *prompt, int min, int max) {
  int value;
  char term;
  while (1) {
    printf("%s", prompt);
    if (scanf("%d%c", &value, &term) != 2 || term != '\n') {
      printf("[Error] Invalid input. Please enter a whole number.\n");
      clearInputBuffer();
    } else if (value < min || value > max) {
      printf("[Error] Value must be between %d and %d.\n", min, max);
    } else {
      return value;
    }
  }
}

/* Safe non-empty string input */
void getValidString(const char *prompt, char *buffer, int maxLen) {
  while (1) {
    printf("%s", prompt);
    if (fgets(buffer, maxLen, stdin) != NULL) {
      size_t len = strlen(buffer);
      if (len > 0 && buffer[len - 1] == '\n') {
        buffer[len - 1] = '\0';
        len--;
      } else {
        clearInputBuffer();
      }
      // Check for empty or whitespace-only string
      int hasChar = 0;
      for (size_t i = 0; i < len; i++) {
        if (!isspace((unsigned char)buffer[i])) {
          hasChar = 1;
          break;
        }
      }
      if (hasChar)
        return;
    }
    printf("[Error] Name cannot be empty.\n");
  }
}

/* Case-insensitive check for duplicate product names */
int isDuplicateName(Product items[], int count, const char *name) {
  for (int i = 0; i < count; i++) {
#ifdef _WIN32
    if (_stricmp(items[i].name, name) == 0)
      return 1;
#else
    if (strcasecmp(items[i].name, name) == 0)
      return 1;
#endif
  }
  return 0;
}

/* Adds a new product with duplicate and bounds validation */
void addProduct(Product items[], int *count) {
  if (*count >= MAX_ITEMS) {
    printf("[Error] Maximum catalog limit (%d items) reached.\n", MAX_ITEMS);
    return;
  }

  char name[MAX_NAME_LEN];
  getValidString("Enter Product Name: ", name, MAX_NAME_LEN);

  if (isDuplicateName(items, *count, name)) {
    printf("[Warning] A product named '%s' already exists! Duplicate entry "
           "rejected.\n",
           name);
    return;
  }

  int weight = getValidInt(
      "Enter Storage Space Required (units, 1 - 5000): ", 1, MAX_CAPACITY);
  int profit = getValidInt("Enter Net Profit ($1 - $100000): ", 1, 100000);

  items[*count].id = *count + 1;
  strcpy(items[*count].name, name);
  items[*count].weight = weight;
  items[*count].profit = profit;
  (*count)++;

  printf("[OK] Added '%s' (Space: %d, Profit: $%d, Ratio: $%.2f/unit).\n", name,
         weight, profit, (double)profit / weight);
}

/* Loads a curated dataset where Greedy fails to find the optimal solution */
void loadSampleData(Product items[], int *count, int *capacity) {
  *capacity = 50;
  *count = 4;

  Product samples[4] = {
      {1, "Industrial Server Rack", 10,
       60}, // Ratio: $6.00/unit (Greedy picks first)
      {2, "Medical MRI Coil", 20,
       100}, // Ratio: $5.00/unit (Greedy picks second)
      {3, "Solar Inverter Array", 30,
       120}, // Ratio: $4.00/unit (Optimal pairs with #2)
      {4, "Oversized Turbine", 65, 500} // Edge case: Exceeds capacity (50)
  };

  for (int i = 0; i < 4; i++) {
    items[i] = samples[i];
  }

  printf("\n[OK] Loaded Preset Scenario (Capacity = 50 units):\n");
  printf("     Includes an oversized edge-case item and a classic Greedy-trap "
         "combination.\n");
}

/* Displays all items and flags items that exceed capacity */
void displayInventory(Product items[], int count, int capacity) {
  if (count == 0) {
    printf("\n[Info] Inventory catalog is empty. Add products or load the "
           "preset scenario.\n");
    return;
  }

  printf("\n%-4s | %-24s | %-8s | %-10s | %-10s | %-12s\n", "ID",
         "Product Name", "Space", "Profit", "$/Unit", "Status");
  printf("---------------------------------------------------------------------"
         "-----------\n");
  for (int i = 0; i < count; i++) {
    double ratio = (double)items[i].profit / items[i].weight;
    const char *status =
        (items[i].weight > capacity) ? "TOO LARGE" : "Eligible";
    printf("%-4d | %-24s | %-8d | $%-9d | $%-9.2f | %-12s\n", items[i].id,
           items[i].name, items[i].weight, items[i].profit, ratio, status);
  }
}

/* 0/1 Knapsack Dynamic Programming Solver (Exact Optimal Solution) */
void solveDP(Product items[], int count, int capacity, int *outProfit,
             int *outWeight, int selected[]) {
  // Dynamically allocate DP table: (count + 1) x (capacity + 1)
  int **dp = (int **)malloc((count + 1) * sizeof(int *));
  for (int i = 0; i <= count; i++) {
    dp[i] = (int *)calloc((capacity + 1), sizeof(int));
  }

  // Build table bottom-up
  for (int i = 1; i <= count; i++) {
    int w = items[i - 1].weight;
    int p = items[i - 1].profit;
    for (int c = 0; c <= capacity; c++) {
      if (w <= c) {
        int includeVal = p + dp[i - 1][c - w];
        int excludeVal = dp[i - 1][c];
        dp[i][c] = (includeVal > excludeVal) ? includeVal : excludeVal;
      } else {
        dp[i][c] = dp[i - 1][c];
      }
    }
  }

  *outProfit = dp[count][capacity];
  *outWeight = 0;

  // Backtrack to find which items were chosen
  int c = capacity;
  for (int i = count; i > 0; i--) {
    if (dp[i][c] != dp[i - 1][c]) {
      selected[i - 1] = 1;
      *outWeight += items[i - 1].weight;
      c -= items[i - 1].weight;
    } else {
      selected[i - 1] = 0;
    }
  }

  for (int i = 0; i <= count; i++)
    free(dp[i]);
  free(dp);
}

/* Greedy Heuristic Solver (Sorts by Profit/Weight ratio descending) */
void solveGreedy(Product items[], int count, int capacity, int *outProfit,
                 int *outWeight, int selected[]) {
  int indices[MAX_ITEMS];
  for (int i = 0; i < count; i++) {
    indices[i] = i;
    selected[i] = 0;
  }

  // Sort indices by profit-to-weight ratio descending
  for (int i = 0; i < count - 1; i++) {
    for (int j = 0; j < count - i - 1; j++) {
      double r1 = (double)items[indices[j]].profit / items[indices[j]].weight;
      double r2 =
          (double)items[indices[j + 1]].profit / items[indices[j + 1]].weight;
      if (r1 < r2) {
        int temp = indices[j];
        indices[j] = indices[j + 1];
        indices[j + 1] = temp;
      }
    }
  }

  *outProfit = 0;
  *outWeight = 0;

  for (int i = 0; i < count; i++) {
    int idx = indices[i];
    if (*outWeight + items[idx].weight <= capacity) {
      selected[idx] = 1;
      *outWeight += items[idx].weight;
      *outProfit += items[idx].profit;
    }
  }
}

/* Executes optimization and prints explainable output & optional comparison */
void runOptimization(Product items[], int count, int capacity,
                     int compareMode) {
  // Edge Case 1: Empty input
  if (count == 0) {
    printf("\n[Edge Case Handled] No products in inventory. Please add items "
           "before optimizing.\n");
    return;
  }

  // Edge Case 2: Unreachable target (all items exceed capacity)
  int feasibleItems = 0;
  for (int i = 0; i < count; i++) {
    if (items[i].weight <= capacity)
      feasibleItems++;
  }
  if (feasibleItems == 0) {
    printf("\n[Edge Case Handled] Unreachable Capacity Constraint!\n");
    printf("Every product in the catalog requires more space than the "
           "warehouse capacity (%d units).\n",
           capacity);
    printf("Selected Items: None | Total Profit: $0\n");
    return;
  }

  int dpSelected[MAX_ITEMS] = {0};
  int dpProfit = 0, dpWeight = 0;
  solveDP(items, count, capacity, &dpProfit, &dpWeight, dpSelected);

  printf("\n============================================================\n");
  printf("          OPTIMAL WAREHOUSE PLAN (DYNAMIC PROGRAMMING)      \n");
  printf("============================================================\n");
  printf("Selected Products:\n");
  for (int i = 0; i < count; i++) {
    if (dpSelected[i]) {
      printf("  [+] %-24s | Space: %4d units | Profit: $%d\n", items[i].name,
             items[i].weight, items[i].profit);
    }
  }

  printf("\nRejected / Skipped Products (Explainability):\n");
  int anySkipped = 0;
  for (int i = 0; i < count; i++) {
    if (!dpSelected[i]) {
      anySkipped = 1;
      if (items[i].weight > capacity) {
        printf("  [-] %-24s | Reason: Exceeds total capacity (%d > %d)\n",
               items[i].name, items[i].weight, capacity);
      } else {
        printf("  [-] %-24s | Reason: Lower combined profit yield than "
               "selected set\n",
               items[i].name);
      }
    }
  }
  if (!anySkipped)
    printf("  (None - all products fit within capacity!)\n");

  printf("------------------------------------------------------------\n");
  printf("Total Space Used : %d / %d units (%.1f%% utilization)\n", dpWeight,
         capacity, (100.0 * dpWeight) / capacity);
  printf("Unused Capacity  : %d units\n", capacity - dpWeight);
  printf("MAXIMUM PROFIT   : $%d\n", dpProfit);
  printf("============================================================\n");

  if (compareMode) {
    int greedySelected[MAX_ITEMS] = {0};
    int greedyProfit = 0, greedyWeight = 0;
    solveGreedy(items, count, capacity, &greedyProfit, &greedyWeight,
                greedySelected);

    printf("\n============================================================\n");
    printf("       COMPARISON MODE: DYNAMIC PROGRAMMING VS. GREEDY      \n");
    printf("============================================================\n");
    printf("%-22s | %-18s | %-18s\n", "Metric", "Dynamic Prog (DP)",
           "Greedy (Ratio)");
    printf("------------------------------------------------------------\n");
    printf("%-22s | $%-17d | $%-17d\n", "Total Profit", dpProfit, greedyProfit);
    printf("%-22s | %-13d/%-4d | %-13d/%-4d\n", "Space Utilized", dpWeight,
           capacity, greedyWeight, capacity);
    printf("%-22s | %-18d | %-18d\n", "Remaining Empty Space",
           capacity - dpWeight, capacity - greedyWeight);
    printf("------------------------------------------------------------\n");

    printf("Greedy Selected Items:\n");
    for (int i = 0; i < count; i++) {
      if (greedySelected[i]) {
        printf("  * %-24s (Ratio: $%.2f/unit)\n", items[i].name,
               (double)items[i].profit / items[i].weight);
      }
    }

    printf("\nAlgorithmic Explanation:\n");
    if (dpProfit > greedyProfit) {
      printf("-> DP outperformed Greedy by +$%d!\n", dpProfit - greedyProfit);
      printf("-> Why? Greedy picked high profit-per-unit items first, leaving "
             "%d units\n",
             capacity - greedyWeight);
      printf("   of dead space that couldn't fit another item. DP evaluated "
             "all combinations\n");
      printf("   to pack the warehouse more effectively.\n");
    } else {
      printf("-> Both algorithms achieved the same profit ($%d) on this "
             "dataset.\n",
             dpProfit);
      printf("-> Tip: Run Option 2 (Load Preset Scenario) and then Option 6 to "
             "see\n");
      printf("   a case where Greedy fails to find the optimal profit.\n");
    }
    printf("============================================================\n");
  }
}

/* Prints a C string safely escaped as a JSON string literal */
void printJsonString(const char *s) {
  putchar('"');
  for (const unsigned char *p = (const unsigned char *)s; *p != '\0'; p++) {
    switch (*p) {
    case '"':
      printf("\\\"");
      break;
    case '\\':
      printf("\\\\");
      break;
    case '\b':
      printf("\\b");
      break;
    case '\f':
      printf("\\f");
      break;
    case '\n':
      printf("\\n");
      break;
    case '\r':
      printf("\\r");
      break;
    case '\t':
      printf("\\t");
      break;
    default:
      if (*p < 0x20) {
        printf("\\u%04x", *p);
      } else {
        putchar(*p);
      }
      break;
    }
  }
  putchar('"');
}

/* Reads one line from stdin into buffer (maxLen includes NUL) and trims
 * trailing CR/LF */
int readLineTrimmed(char *buffer, int maxLen) {
  if (fgets(buffer, maxLen, stdin) == NULL) {
    return 0;
  }
  size_t len = strlen(buffer);
  int sawNewline = (len > 0 && buffer[len - 1] == '\n');
  while (len > 0 && (buffer[len - 1] == '\n' || buffer[len - 1] == '\r')) {
    buffer[--len] = '\0';
  }
  if (!sawNewline) {
    clearInputBuffer();
  }
  return 1;
}

/* Prints a JSON error object and returns exit code 1 */
static int printJsonError(const char *msg) {
  printf("{\"status\":\"error\",\"error\":");
  printJsonString(msg);
  printf("}\n");
  return 1;
}

/* Non-interactive JSON solver mode for server integration (--solve-json) */
int runSolveJsonMode(void) {
  char line[256];
  if (!readLineTrimmed(line, sizeof(line))) {
    return printJsonError(
        "Missing header line (expected '<capacity> <count>').");
  }

  int capacity = 0;
  int count = 0;
  if (sscanf(line, "%d %d", &capacity, &count) != 2) {
    return printJsonError(
        "Invalid header format (expected '<capacity> <count>').");
  }
  if (capacity < 1 || capacity > MAX_CAPACITY) {
    return printJsonError("Capacity must be between 1 and 5000.");
  }
  if (count < 0 || count > MAX_ITEMS) {
    return printJsonError("Product count must be between 0 and 50.");
  }

  Product items[MAX_ITEMS];
  for (int i = 0; i < count; i++) {
    if (!readLineTrimmed(line, sizeof(line))) {
      return printJsonError("Unexpected EOF while reading product metrics.");
    }
    int id = 0, weight = 0, profit = 0;
    if (sscanf(line, "%d %d %d", &id, &weight, &profit) != 3) {
      return printJsonError("Invalid product metrics format (expected '<id> "
                            "<weight> <profit>').");
    }
    if (weight < 1 || weight > MAX_CAPACITY) {
      return printJsonError("Product weight must be between 1 and 5000.");
    }
    if (profit < 1 || profit > 100000) {
      return printJsonError("Product profit must be between 1 and 100000.");
    }

    char nameBuf[MAX_NAME_LEN];
    if (!readLineTrimmed(nameBuf, MAX_NAME_LEN)) {
      return printJsonError("Unexpected EOF while reading product name.");
    }
    int hasChar = 0;
    for (size_t k = 0; nameBuf[k] != '\0'; k++) {
      if (!isspace((unsigned char)nameBuf[k])) {
        hasChar = 1;
        break;
      }
    }
    if (!hasChar) {
      return printJsonError("Product name cannot be empty.");
    }

    items[i].id = id;
    strcpy(items[i].name, nameBuf);
    items[i].weight = weight;
    items[i].profit = profit;
  }

  if (count == 0) {
    printf("{\"status\":\"empty\",\"capacity\":%d,\"count\":0,\"message\":",
           capacity);
    printJsonString("No products in inventory. Add items before optimizing.");
    printf("}\n");
    return 0;
  }

  int feasibleItems = 0;
  for (int i = 0; i < count; i++) {
    if (items[i].weight <= capacity)
      feasibleItems++;
  }

  if (feasibleItems == 0) {
    char msg[160];
    snprintf(msg, sizeof(msg),
             "Every product in the catalog requires more space than the "
             "warehouse capacity (%d units).",
             capacity);
    printf(
        "{\"status\":\"unreachable\",\"capacity\":%d,\"count\":%d,\"message\":",
        capacity, count);
    printJsonString(msg);
    printf(",\"dp\":{\"profit\":0,\"weight\":0,\"unused\":%d,"
           "\"utilizationPct\":0.0,\"selectedIds\":[],\"skipped\":[",
           capacity);
    for (int i = 0; i < count; i++) {
      if (i > 0)
        putchar(',');
      printf("{\"id\":%d,\"name\":", items[i].id);
      printJsonString(items[i].name);
      printf(",\"reason\":\"exceeds_capacity\"}");
    }
    printf("]}}\n");
    return 0;
  }

  int dpSelected[MAX_ITEMS] = {0};
  int dpProfit = 0, dpWeight = 0;
  solveDP(items, count, capacity, &dpProfit, &dpWeight, dpSelected);

  int greedySelected[MAX_ITEMS] = {0};
  int greedyProfit = 0, greedyWeight = 0;
  solveGreedy(items, count, capacity, &greedyProfit, &greedyWeight,
              greedySelected);

  int deltaProfit = dpProfit - greedyProfit;
  char explanation[320];
  if (deltaProfit > 0) {
    snprintf(explanation, sizeof(explanation),
             "DP outperformed Greedy by +$%d! Greedy picked high "
             "profit-per-unit items first, leaving %d units of dead space that "
             "couldn't fit another item. DP evaluated all combinations to pack "
             "the warehouse more effectively.",
             deltaProfit, capacity - greedyWeight);
  } else {
    snprintf(explanation, sizeof(explanation),
             "Both algorithms achieved the same profit ($%d) on this dataset.",
             dpProfit);
  }

  printf("{\"status\":\"ok\",\"capacity\":%d,\"count\":%d,", capacity, count);
  printf("\"dp\":{\"profit\":%d,\"weight\":%d,\"unused\":%d,\"utilizationPct\":"
         "%.1f,\"selectedIds\":[",
         dpProfit, dpWeight, capacity - dpWeight,
         (100.0 * dpWeight) / capacity);
  int first = 1;
  for (int i = 0; i < count; i++) {
    if (dpSelected[i]) {
      if (!first)
        putchar(',');
      printf("%d", items[i].id);
      first = 0;
    }
  }
  printf("],\"skipped\":[");
  first = 1;
  for (int i = 0; i < count; i++) {
    if (!dpSelected[i]) {
      if (!first)
        putchar(',');
      const char *reason = (items[i].weight > capacity)
                               ? "exceeds_capacity"
                               : "lower_combined_yield";
      printf("{\"id\":%d,\"name\":", items[i].id);
      printJsonString(items[i].name);
      printf(",\"reason\":\"%s\"}", reason);
      first = 0;
    }
  }
  printf("]},");

  printf("\"greedy\":{\"profit\":%d,\"weight\":%d,\"unused\":%d,"
         "\"utilizationPct\":%.1f,\"selectedIds\":[",
         greedyProfit, greedyWeight, capacity - greedyWeight,
         (100.0 * greedyWeight) / capacity);
  first = 1;
  for (int i = 0; i < count; i++) {
    if (greedySelected[i]) {
      if (!first)
        putchar(',');
      printf("%d", items[i].id);
      first = 0;
    }
  }
  printf("]},\"deltaProfit\":%d,\"explanation\":", deltaProfit);
  printJsonString(explanation);
  printf("}\n");
  return 0;
}