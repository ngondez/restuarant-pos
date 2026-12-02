CK'S POS - PRINTING UPDATE

Changes in this update:
- Direct checkout now requests a kitchen ticket as well as the customer receipt.
- Held orders print a kitchen ticket when saved/held; checkout of a retrieved held order does not send a duplicate kitchen ticket.
- Kitchen ticket and receipt pages trigger printing automatically (no in-page confirmation prompt).
- Launch_POS_Silent_Print.bat starts the POS in Chrome/Edge kiosk-printing mode to suppress the browser print dialogue, using the system default printer.

Important:
- Silent printing requires Chrome or Edge and a configured Windows default printer.
- The kiosk launcher is intended for a dedicated cashier terminal. Printing both ticket types to separate kitchen/receipt printers is NOT routed in this version; both go to the system default printer unless your printer/Windows setup routes them externally.
- The kiosk launcher starts a local server with `python run_prod.py`. Run it from this project folder with Python and the project's requirements installed.
- To use normal browser mode, start the app using the existing method (not the kiosk BAT). Normal browser printing may show a print dialog.

Suggested first test:
1. Start the POS using Launch_POS_Silent_Print.bat and login.
2. Open a shift if required.
3. Add a menu item and checkout a walk-in sale: kitchen ticket and receipt should print.
4. Hold a table order: kitchen ticket should print once.
5. Retrieve that held order and checkout: only the receipt should print.
