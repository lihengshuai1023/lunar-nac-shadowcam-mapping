#include <cmath>
#include <iomanip>
#include <iostream>
#include <QCoreApplication>
#include "Camera.h"
#include "Cube.h"
#include "IException.h"

int main(int argc, char **argv) {
    QCoreApplication app(argc, argv);
    if (argc != 2) return 2;
    try {
        Isis::Cube cube;
        cube.open(argv[1]);
        auto *camera = cube.camera();
        double sample, line;
        std::cout << std::setprecision(14);
        while (std::cin >> sample >> line) {
            if (!camera->SetImage(sample+1,line+1)) {
                std::cout << "nan nan nan nan nan nan\n";
                continue;
            }
            double p[3], c[3];
            camera->Coordinate(p);
            camera->instrumentBodyFixedPosition(c);
            for (int i=0;i<3;++i) std::cout << p[i]*1000 << ' ';
            for (int i=0;i<3;++i) std::cout << c[i]*1000 << (i==2?'\n':' ');
        }
        return 0;
    } catch (Isis::IException &err) {
        std::cerr << err.toString().toStdString() << '\n';
        return 1;
    }
}
