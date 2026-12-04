#include <cmath>
#include <iomanip>
#include <iostream>
#include <QCoreApplication>
#include "Camera.h"
#include "Cube.h"
#include "IException.h"
int main(int argc,char**argv){
 QCoreApplication app(argc,argv);if(argc!=2)return 2;
 try{
  Isis::Cube cube;cube.open(argv[1]);auto*cam=cube.camera();double x,y;const double R=1737400.,pi=acos(-1.);
  std::cout<<std::setprecision(15);
  while(std::cin>>x>>y){
   const double lat=(-pi/2+2*atan2(hypot(x,y),2*R))*180/pi;
   double lon=atan2(x,y)*180/pi;if(lon<0)lon+=360;
   if(!cam->SetUniversalGround(lat,lon)||cam->Sample()<1||cam->Sample()>cube.sampleCount()||cam->Line()<1||cam->Line()>cube.lineCount()){
    std::cout<<"nan nan nan nan nan nan\n";continue;
   }
   const double s=cam->Sample(),l=cam->Line();double p[3];
   if(!cam->SetImage(s,l)){std::cout<<"nan nan nan nan nan nan\n";continue;}
   cam->Coordinate(p);for(double &v:p)v*=1000;
   const double r=sqrt(p[0]*p[0]+p[1]*p[1]+p[2]*p[2]);
   const double xx=2*R*p[1]/(r-p[2]),yy=2*R*p[0]/(r-p[2]);
   std::cout<<s<<' '<<l<<' '<<p[0]<<' '<<p[1]<<' '<<p[2]<<' '<<hypot(xx-x,yy-y)<<'\n';
  }
 }catch(Isis::IException &e){std::cerr<<e.toString().toStdString()<<'\n';return 1;}
 return 0;
}
