#include <iostream>
#include <iomanip>
#include <cstdlib>
#include <string>
#include <ctime>
using namespace std;

int main()
{
	srand(time(0));
    string name,product[15];
    int quantity[5],a,s,payment;
    double price[5],total[5];
    double subtotal = 0,discount,vat,Tcash;
    double cash, Mpesa, Balance = 0;
    char letters[]="ABCDEFGHIJKLMNOPQRSTUVWXYZ";

    time_t now = time(0);
    cout << "-----_______------______------_____-----\n";
    cout << "          SMART TILL POS\n";
    cout << "-_-_-_-_-_-_-_-_-_-_-_-_-_-_-_-_-_-_-\n";

    cout << "Enter cashier name: ";
    getline(cin,name);

    cout << "Enter number of products: ";
    cin >> a;

    for(s = 0; s < a; s++)
    {
        cin.ignore();

        cout << "\nEnter product name: ";
        getline(cin, product[s]);

        cout << "Enter unit price: ";
        cin >> price[s];

        cout << "Enter quantity: ";
        cin >> quantity[s];

        total[s] = price[s] * quantity[s];

        subtotal = subtotal + total[s];
    }

    cout << "\nEnter discount amount: ";
    cin >> discount;

    if(discount > subtotal)
    {
        discount = subtotal;
    }

    vat = subtotal * 16/100;

    Tcash = subtotal - discount + vat;

    cout << "\nPAYMENT METHOD\n";
    cout << "1. Cash\n";
    cout << "2. Card\n";
    cout << "3. Mpesa\n";
    cout << "Choose payment: ";
    cin >> payment;

    if(payment == 1)
    {
        do
        {
            cout << "Enter cash received: ";
            cin >> cash;

            if(cash < Tcash)
            {
                cout << "Insufficient cash!\n";
            }

        } while(cash < Tcash);

        Balance = cash - Tcash;
    }
    else if(payment == 2)
    {
        cash = Tcash;
    }
    else if(payment == 3)
	{
		cash = Tcash;
	}
    else
    {
        cout << "Invalid payment method!";
        return 0;
    }

    // GENERATE RECEIPT

    cout << "\n";
    cout << "              SMART TILL\n";
    cout << "          [SMART TILL POS]\n";
    cout << "          [NAIROBI/MFANGANO]\n";
    cout << "========================================\n";

    cout << "Receipt No:";
    for(int i=0;i<2;i++)
	{
		cout<<letters[rand()%26];
	}
	for(int i=0;i<6;i++)
	{
		cout<<rand()%10;
	}
	cout << endl;//move time to the next line
		
    cout << "Date: " << ctime(&now);
    cout << "Cashier: " << name << endl;

    cout << "----------------------------------------\n";

    cout << left << setw(10) << "Product"
         << right << setw(5) << "Quantity"
         << setw(10) << "Price"
         << setw(10) << "Total" << endl;

    cout << "----------------------------------------\n";

    for(s = 0; s < a; s++)
    {
        cout << left << setw(10) << product[s]
             << right << setw(5) << quantity[s]
             << setw(10) << fixed << setprecision(2) << price[s]
             << setw(10) << total[s] << endl;
    }
    cout << left << setw(20) << "Subtotal:"
         << right << setw(10) << subtotal << endl;

    cout << left << setw(20) << "Discount:"
         << right << setw(10) << discount << endl;

    cout << left << setw(20) << "VAT:"
         << right << setw(10) << vat << endl;//GENERATE DIFFERENT PERCENTAGE VAT THE HIGHER THE GOODS THE HIGHER THE VAT 

    cout << "----------------------------------------\n";

    cout << left << setw(20) << "TOTAL:"
         << right << setw(10) << Tcash << endl;

    cout << left << setw(20) << "Payment:"
         << right << setw(10) << cash << endl;

    cout << left << setw(20) << "Change:"
         << right << setw(10) << Balance << endl;

    cout << "----------------------------------------\n";
    cout << "====================================\n";
    cout << "          THANK YOU FOR SHOPPING WITH US!\n";
    cout << "****************************************\n";

    return 0;
}